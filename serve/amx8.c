/* Multiply bf16 inputs by a matrix that is kept with 8 bits for each weight, on processors with Intel AMX (Sapphire Rapids and later).
 *
 * serve/cpu_server.py compiles this file by itself:
 *   gcc -O3 -shared -fPIC -fopenmp -mavx512f -mavx512bw -mavx512vl -mavx512vbmi -mavx512bf16 -mamx-tile -mamx-bf16 amx8.c
 *
 * Why: writing a reply is limited by the speed of the memory, reading a page by arithmetic. So the weights stay small in memory (one byte) and are
 * widened to bf16 only inside the cache, a small panel at a time. A whole number from -127 to 127 fits bf16 exactly and the scale of an output is applied
 * to its finished sum, so nothing is rounded besides the 8 bits themselves. One pass over 16 tokens reads the weights once, as one pass over 1 token does.
 *
 * Layout: panels of 16 outputs. In a panel, blocks of 32 inputs. A block is one AMX tile: 16 rows (pairs of inputs) x 16 outputs x 2, 512 bytes.
 * A byte holds sign and size, and every 64 bytes stand in the order that the widening step wants.
 */
#include <immintrin.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef TOKENS
#define TOKENS 128                    /* tokens that go through a matrix together: their inputs stay in the cache of a core */
#define INPUTS 1024                   /* inputs that are summed before the sums are put aside: their weights stay close */
#endif
#define SEEN __asm__ volatile("" ::: "memory")      /* the compiler does not know that a tile reads memory: everything written must be there */

static uint8_t LO[128], HI[128];

int amx8_ready(void) {                /* 1: this processor can do it and the system allows it */
    __builtin_cpu_init();
    if (!__builtin_cpu_supports("avx512vbmi") || !__builtin_cpu_supports("avx512bf16") || !__builtin_cpu_supports("amx-bf16")) return 0;
    if (syscall(SYS_arch_prctl, 0x1023, 18)) return 0;                      /* ARCH_REQ_XCOMP_PERM for the tile data */
    for (int v = 0; v < 128; v++) {
        float f = (float)v;
        uint32_t b;
        memcpy(&b, &f, 4);
        LO[v] = (uint8_t)(b >> 16);
        HI[v] = (uint8_t)(b >> 24);
    }
    return 1;
}

/* weights (out x in, whole numbers -127..127) -> packed. dst: ceil(out/16)*16 * ceil(in/32)*32 bytes */
void amx8_pack(const int8_t *w, long out, long in, uint8_t *dst) {
    long panels = (out + 15) / 16, blocks = (in + 31) / 32;
#pragma omp parallel for schedule(static)
    for (long p = 0; p < panels; p++)
        for (long b = 0; b < blocks; b++) {
            uint8_t *d = dst + (p * blocks + b) * 512;
            for (int row = 0; row < 16; row++)
                for (int o = 0; o < 16; o++)
                    for (int k = 0; k < 2; k++) {
                        long i = b * 32 + row * 2 + k, j = p * 16 + o;
                        int v = (i < in && j < out) ? w[j * in + i] : 0;
                        int at = o * 2 + k;                                      /* number of the word in its row of 32 */
                        d[(row / 2) * 64 + (at / 8) * 16 + (row % 2) * 8 + at % 8] = (uint8_t)(v < 0 ? 0x80 | -v : v);
                    }
        }
}

static inline __attribute__((always_inline)) void widen(const uint8_t *restrict p, uint8_t *restrict d, __m512i l0, __m512i l1, __m512i h0, __m512i h1) {
    const __m512i sign = _mm512_set1_epi8((char)0x80);
    for (int i = 0; i < 8; i++) {
        __m512i w = _mm512_load_si512(p + 64 * i);
        __m512i lo = _mm512_permutex2var_epi8(l0, w, l1), hi = _mm512_permutex2var_epi8(h0, w, h1);
        hi = _mm512_ternarylogic_epi64(hi, w, sign, 0xF8);                        /* hi | (w & sign) */
        _mm512_store_si512(d + 128 * i, _mm512_unpacklo_epi8(lo, hi));
        _mm512_store_si512(d + 128 * i + 64, _mm512_unpackhi_epi8(lo, hi));
    }
}

typedef struct { uint8_t palette, start, r[14]; uint16_t colsb[16]; uint8_t rows[16]; } __attribute__((packed)) Config;

static void configure(int a0, int a1) {                                      /* rows of the two groups of tokens */
    Config c;
    memset(&c, 0, sizeof c);
    c.palette = 1;
    int rows[8] = {a0, a0, a1, a1, 16, 16, a0, a1};
    for (int i = 0; i < 8; i++) { c.rows[i] = rows[i] ? rows[i] : 1; c.colsb[i] = 64; }
    SEEN;
    _tile_loadconfig(&c);
}

/* y (n x out, bf16) = x (n x in, bf16) * weights * scale */
void amx8_mm(const uint16_t *x, long n, const uint8_t *w, const float *scale, long out, long in, uint16_t *y) {
    long panels = (out + 15) / 16, blocks = (in + 31) / 32, pairs = (panels + 1) / 2;
    long most = n < TOKENS ? n : TOKENS, groups = (most + 15) / 16;
    uint8_t *A = aligned_alloc(64, groups * blocks * 1024);
    for (long t0 = 0; t0 < n; t0 += TOKENS) {
        long m = n - t0 < TOKENS ? n - t0 : TOKENS, g = (m + 15) / 16;
#pragma omp parallel
        {
#pragma omp for schedule(static)
            for (long t = 0; t < g * 16; t++) {                                  /* inputs: groups of 16 tokens, blocks of 32 inputs */
                const uint16_t *s = x + (t0 + t) * in;
                for (long b = 0; b < blocks; b++) {
                    uint8_t *d = A + ((t / 16) * blocks + b) * 1024 + (t % 16) * 64;
                    long left = in - b * 32;
                    if (t >= m) _mm512_store_si512(d, _mm512_setzero_si512());
                    else _mm512_store_si512(d, _mm512_maskz_loadu_epi16(left >= 32 ? 0xFFFFFFFFu : (1u << left) - 1, s + b * 32));
                }
            }
            char before[64] __attribute__((aligned(64)));
            _tile_storeconfig(before);
            const __m512i l0 = _mm512_loadu_si512(LO), l1 = _mm512_loadu_si512(LO + 64), h0 = _mm512_loadu_si512(HI), h1 = _mm512_loadu_si512(HI + 64);
            long keep = blocks < INPUTS / 32 ? blocks : INPUTS / 32;
            uint8_t *B = aligned_alloc(64, 2 * keep * 1024);
            float *C = aligned_alloc(64, 2 * (g + 1) * 16 * 16 * 4);
            float *D = C + 2 * g * 256;
            int have0 = -1, have1 = -1;
#pragma omp for schedule(dynamic, 1)
            for (long q = 0; q < pairs; q++) {
                int two = 2 * q + 1 < panels;
                const uint8_t *w0 = w + 2 * q * blocks * 512, *w1 = two ? w0 + blocks * 512 : w0;
                memset(C, 0, 2 * (g + 1) * 1024);
                if (g <= 2) {                                                    /* a few tokens: one pass over the weights, nothing put aside */
                    int r0 = m < 16 ? m : 16, r1 = g == 2 ? m - 16 : 0, r2 = r1 ? r1 : r0;
                    if (have0 != r0 || have1 != r2) configure(r0, r2), have0 = r0, have1 = r2;
                    _tile_zero(0); _tile_zero(1); _tile_zero(2); _tile_zero(3);
                    for (long b = 0; b < blocks; b++) {
                        widen(w0 + b * 512, B, l0, l1, h0, h1);
                        widen(w1 + b * 512, B + 1024, l0, l1, h0, h1);
                        SEEN;
                        _tile_loadd(4, B, 64);
                        _tile_loadd(5, B + 1024, 64);
                        _tile_loadd(6, A + b * 1024, 64);
                        if (r1) {
                            _tile_loadd(7, A + (blocks + b) * 1024, 64);
                            _tile_dpbf16ps(0, 6, 4); _tile_dpbf16ps(1, 6, 5); _tile_dpbf16ps(2, 7, 4); _tile_dpbf16ps(3, 7, 5);
                        } else if (b & 1) { _tile_dpbf16ps(2, 6, 4); _tile_dpbf16ps(3, 6, 5); }      /* two sums in turn, because each waits for its own last step */
                        else { _tile_dpbf16ps(0, 6, 4); _tile_dpbf16ps(1, 6, 5); }
                    }
                    float *c2 = r1 ? C + 512 : D;
                    _tile_stored(0, C, 64); _tile_stored(1, C + 256, 64); _tile_stored(2, c2, 64); _tile_stored(3, c2 + 256, 64);
                    SEEN;
                    if (!r1) for (int i = 0; i < 512; i += 16) _mm512_store_ps(C + i, _mm512_add_ps(_mm512_load_ps(C + i), _mm512_load_ps(D + i)));
                } else
                    for (long b0 = 0; b0 < blocks; b0 += keep) {
                        long nb = blocks - b0 < keep ? blocks - b0 : keep;
                        for (long b = 0; b < nb; b++) {
                            widen(w0 + (b0 + b) * 512, B + 2 * b * 1024, l0, l1, h0, h1);
                            widen(w1 + (b0 + b) * 512, B + (2 * b + 1) * 1024, l0, l1, h0, h1);
                        }
                        for (long k = 0; k < g; k += 2) {
                            int pair = k + 1 < g, r0 = m - k * 16 < 16 ? m - k * 16 : 16, r1 = pair ? (m - (k + 1) * 16 < 16 ? m - (k + 1) * 16 : 16) : 0;
                            const uint8_t *a0 = A + (k * blocks + b0) * 1024, *a1 = a0 + blocks * 1024;
                            float *c = C + 2 * k * 256;
                            if (have0 != r0 || have1 != r1) configure(r0, r1), have0 = r0, have1 = r1;
                            SEEN;
                            _tile_loadd(0, c, 64); _tile_loadd(1, c + 256, 64);
                            if (pair) { _tile_loadd(2, c + 512, 64); _tile_loadd(3, c + 768, 64); }
                            for (long b = 0; b < nb; b++) {
                                _tile_loadd(4, B + 2 * b * 1024, 64);
                                _tile_loadd(5, B + (2 * b + 1) * 1024, 64);
                                _tile_loadd(6, a0 + b * 1024, 64);
                                _tile_dpbf16ps(0, 6, 4); _tile_dpbf16ps(1, 6, 5);
                                if (pair) { _tile_loadd(7, a1 + b * 1024, 64); _tile_dpbf16ps(2, 7, 4); _tile_dpbf16ps(3, 7, 5); }
                            }
                            _tile_stored(0, c, 64); _tile_stored(1, c + 256, 64);
                            if (pair) { _tile_stored(2, c + 512, 64); _tile_stored(3, c + 768, 64); }
                            SEEN;
                        }
                    }
                for (int side = 0; side <= two; side++) {
                    long o = (2 * q + side) * 16, left = out - o;
                    __mmask16 mask = left >= 16 ? 0xFFFF : (__mmask16)((1u << left) - 1);
                    __m512 s = _mm512_maskz_loadu_ps(mask, scale + o);
                    for (long t = 0; t < m; t++) {
                        __m512 v = _mm512_mul_ps(s, _mm512_load_ps(C + (2 * (t / 16) + side) * 256 + (t % 16) * 16));
                        _mm256_mask_storeu_epi16(y + (t0 + t) * out + o, mask, (__m256i)_mm512_cvtneps_pbh(v));
                    }
                }
            }
            if (before[0]) _tile_loadconfig(before);                             /* leave the tiles as another library had set them */
            else _tile_release();
            free(B);
            free(C);
        }
    }
    free(A);
}

/* ---- attention ------------------------------------------------------------------------------------------------------------------------------
 * Keys and values stay in the layout of the tiles, so that nothing is laid out again for every token. For one head:
 *   keys    panels of 16 places: dim/32 tiles of 16 rows (pairs of numbers) x 16 places x 2
 *   values  blocks of 32 places: dim/16 tiles of 16 rows (pairs of places) x 16 numbers x 2
 * dim must be a multiple of 32, room (places for each head) too.
 */
void amx8_keep(const uint16_t *k, const uint16_t *v, long heads, long t, long dim, long at, long room, uint16_t *K, uint16_t *V) {
#pragma omp parallel for schedule(static)
    for (long h = 0; h < heads; h++)
        for (long i = 0; i < t; i++) {
            long s = at + i;
            const uint16_t *a = k + (h * t + i) * dim, *b = v + (h * t + i) * dim;
            uint16_t *p = K + (h * room + s / 16 * 16) * dim, *q = V + (h * room + s / 32 * 32) * dim;
            for (long d = 0; d < dim; d++) {
                p[d / 2 * 32 + s % 16 * 2 + d % 2] = a[d];
                q[d / 16 * 512 + s % 32 / 2 * 32 + d % 16 * 2 + s % 2] = b[d];
            }
        }
}

static inline __m512 expo(__m512 x) {                                        /* e^x for x <= 0, relative error about 1e-7 */
    const __mmask16 low = _mm512_cmp_ps_mask(x, _mm512_set1_ps(-87.0f), _CMP_LT_OQ);
    __m512 n = _mm512_roundscale_ps(_mm512_mul_ps(x, _mm512_set1_ps(1.44269504f)), 8);
    __m512 r = _mm512_fnmadd_ps(n, _mm512_set1_ps(0.693359375f), x);
    r = _mm512_fnmadd_ps(n, _mm512_set1_ps(-2.12194440e-4f), r);
    __m512 p = _mm512_set1_ps(1.9875691500e-4f);
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(1.3981999507e-3f));
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(8.3334519073e-3f));
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(4.1665795894e-2f));
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(1.6666665459e-1f));
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(5.0000001201e-1f));
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(1.0f));
    p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(1.0f));
    return _mm512_mask_blend_ps(low, _mm512_scalef_ps(p, n), _mm512_setzero_ps());
}

/* q: heads x t x dim. y: t x heads x dim. mask: t x have bytes, 0 = must not look there; NULL = may look everywhere */
void amx8_attend(const uint16_t *q, long heads, long t, long dim, const uint16_t *K, const uint16_t *V, long kv, long room, long have, const uint8_t *mask, float scale, uint16_t *y) {
    long parts = (t + 31) / 32, wide = (have + 31) / 32 * 32, deep = dim / 32, share = heads / kv;
#pragma omp parallel
    {
        char before[64] __attribute__((aligned(64)));
        _tile_storeconfig(before);
        float *S = aligned_alloc(64, 32 * wide * 4), *O = aligned_alloc(64, 32 * dim * 4);
        uint16_t *P = aligned_alloc(64, 32 * wide * 2), *Q = aligned_alloc(64, 32 * dim * 2);
        int have0 = -1, have1 = -1;
#pragma omp for collapse(2) schedule(dynamic, 1)
        for (long h = 0; h < heads; h++)
            for (long part = 0; part < parts; part++) {
                long t0 = part * 32, m = t - t0 < 32 ? t - t0 : 32;
                int r0 = m < 16 ? m : 16, r1 = m - r0, r2 = r1 ? r1 : r0;
                const uint16_t *k = K + h / share * room * dim, *v = V + h / share * room * dim;
                if (have0 != r0 || have1 != r2) configure(r0, r2), have0 = r0, have1 = r2;
                memcpy(Q, q + (h * t + t0) * dim, m * dim * 2);
                SEEN;
                for (long s = 0; s < wide; s += 32) {                                                        /* 32 questions x 32 places */
                    _tile_zero(0); _tile_zero(1); _tile_zero(2); _tile_zero(3);
                    for (long d = 0; d < deep; d++) {
                        _tile_loadd(4, k + s * dim + d * 512, 64);
                        _tile_loadd(5, k + (s + 16) * dim + d * 512, 64);
                        _tile_loadd(6, Q + d * 32, dim * 2);
                        _tile_dpbf16ps(0, 6, 4); _tile_dpbf16ps(1, 6, 5);
                        if (r1) { _tile_loadd(7, Q + 16 * dim + d * 32, dim * 2); _tile_dpbf16ps(2, 7, 4); _tile_dpbf16ps(3, 7, 5); }
                    }
                    _tile_stored(0, S + s, wide * 4); _tile_stored(1, S + s + 16, wide * 4);
                    if (r1) { _tile_stored(2, S + 16 * wide + s, wide * 4); _tile_stored(3, S + 16 * wide + s + 16, wide * 4); }
                }
                SEEN;
                for (long i = 0; i < m; i++) {
                    float *x = S + i * wide;
                    const uint8_t *ok = mask ? mask + (t0 + i) * have : NULL;
                    const __m512 none = _mm512_set1_ps(-1e30f), by = _mm512_set1_ps(scale);
                    __m512 top = none, sum = _mm512_setzero_ps();
                    for (long s = 0; s < wide; s += 16) {
                        long left = have - s;
                        __mmask16 see = left >= 16 ? 0xFFFF : left <= 0 ? 0 : (__mmask16)((1u << left) - 1);
                        if (ok) see = _mm_mask_test_epi8_mask(see, _mm_maskz_loadu_epi8(see, ok + s), _mm_set1_epi8(-1));
                        __m512 z = _mm512_mask_mul_ps(none, see, _mm512_load_ps(x + s), by);
                        _mm512_store_ps(x + s, z);
                        top = _mm512_max_ps(top, z);
                    }
                    top = _mm512_set1_ps(_mm512_reduce_max_ps(top));
                    for (long s = 0; s < wide; s += 16) {
                        __m512 z = expo(_mm512_sub_ps(_mm512_load_ps(x + s), top));
                        _mm512_store_ps(x + s, z);
                        sum = _mm512_add_ps(sum, z);
                    }
                    __m512 over = _mm512_set1_ps(1.0f / _mm512_reduce_add_ps(sum));
                    for (long s = 0; s < wide; s += 32)
                        _mm512_store_si512(P + i * wide + s, (__m512i)_mm512_cvtne2ps_pbh(_mm512_mul_ps(_mm512_load_ps(x + s + 16), over), _mm512_mul_ps(_mm512_load_ps(x + s), over)));
                }
                SEEN;
                for (long d = 0; d < dim; d += 32) {
                    _tile_zero(0); _tile_zero(1); _tile_zero(2); _tile_zero(3);
                    for (long s = 0; s < wide; s += 32) {
                        _tile_loadd(4, v + s * dim + d / 16 * 512, 64);
                        _tile_loadd(5, v + s * dim + (d / 16 + 1) * 512, 64);
                        _tile_loadd(6, P + s, wide * 2);
                        _tile_dpbf16ps(0, 6, 4); _tile_dpbf16ps(1, 6, 5);
                        if (r1) { _tile_loadd(7, P + 16 * wide + s, wide * 2); _tile_dpbf16ps(2, 7, 4); _tile_dpbf16ps(3, 7, 5); }
                    }
                    _tile_stored(0, O + d, dim * 4); _tile_stored(1, O + d + 16, dim * 4);
                    if (r1) { _tile_stored(2, O + 16 * dim + d, dim * 4); _tile_stored(3, O + 16 * dim + d + 16, dim * 4); }
                }
                SEEN;
                for (long i = 0; i < m; i++)
                    for (long d = 0; d < dim; d += 32)
                        _mm512_storeu_si512(y + ((t0 + i) * heads + h) * dim + d, (__m512i)_mm512_cvtne2ps_pbh(_mm512_load_ps(O + i * dim + d + 16), _mm512_load_ps(O + i * dim + d)));
            }
        if (before[0]) _tile_loadconfig(before);
        else _tile_release();
        free(S); free(O); free(P); free(Q);
    }
}
