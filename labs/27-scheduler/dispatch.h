/* SPDX-License-Identifier: MIT. Lab 27, M=1. The compiled order is authoritative. */
struct tile27 {
    uint16_t rows, cols, depth, a, b, z;
};
#include "issued.h"

static volatile uint32_t target27[256];

static void scheduled_projection(unsigned opid, const int8_t *weights,
                                 const float *scale, const float *bias,
                                 float sx, float *out)
{
    int32_t sums[256] = {0};
    for (unsigned t = begin27[opid]; t < begin27[opid+1]; ++t) {
        const struct tile27 *q = &issued27[t];
        unsigned first = q->z / 4;
        unsigned err = npu_gemm(activation + q->a, weights + q->b, target27 + first,
                                q->rows, q->cols, q->depth);
        if (err)
            stop(err);
        for (unsigned j = first; j < first + q->cols; ++j)
            sums[j] += (int32_t)target27[j];
        commands++;
    }
    /* Canonical channel order for the digest, even for a reversed schedule.
       At K <= 48 no sum can overflow int32_t. */
    for (unsigned j = 0; j < ops[opid].n; ++j) {
        integer_hash = (integer_hash ^ (uint32_t)sums[j]) * 16777619u;
        out[j] = sums[j] * sx * scale[j] + bias[j];
    }
}
