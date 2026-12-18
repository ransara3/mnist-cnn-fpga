#include "cnn_sw.h"
#include "params.h"

static int16_t requantize(int64_t sum)
{
    /* Floor(sum / 256), including negative sums, without relying on
       the implementation-defined signed-right-shift rule of C11. */
    int64_t shifted;
    if (sum >= 0)
        shifted = sum / 256;
    else
        shifted = -((-sum + 255) / 256);
    if (shifted > 32767) return 32767;
    if (shifted < -32768) return -32768;
    return (int16_t)shifted;
}

static void convolution(const int16_t *input, int size, int channels,
                        const int16_t *weight, const int32_t *bias,
                        int16_t *output)
{
    const int out_size = size - 4;
    for (int oc = 0; oc < 3; ++oc) {
        for (int oy = 0; oy < out_size; ++oy) {
            for (int ox = 0; ox < out_size; ++ox) {
                int64_t sum = bias[oc];
                for (int ic = 0; ic < channels; ++ic) {
                    for (int ky = 0; ky < 5; ++ky) {
                        for (int kx = 0; kx < 5; ++kx) {
                            const int ia = ic * size * size
                                + (oy + ky) * size + ox + kx;
                            const int wa = (oc * channels + ic) * 25
                                + ky * 5 + kx;
                            /* A signed 16x16 product fits in int32_t. */
                            int32_t product = (int32_t)input[ia]
                                            * (int32_t)weight[wa];
                            sum += product;
                        }
                    }
                }
                output[oc * out_size * out_size + oy * out_size + ox]
                    = requantize(sum);
            }
        }
    }
}

static void pool_relu(const int16_t *input, int size, int16_t *output)
{
    const int out_size = size / 2;
    for (int c = 0; c < 3; ++c) {
        for (int oy = 0; oy < out_size; ++oy) {
            for (int ox = 0; ox < out_size; ++ox) {
                int16_t maximum = 0;
                for (int dy = 0; dy < 2; ++dy) {
                    for (int dx = 0; dx < 2; ++dx) {
                        const int ia = c * size * size
                            + (2 * oy + dy) * size + 2 * ox + dx;
                        if (input[ia] > maximum) maximum = input[ia];
                    }
                }
                output[c * out_size * out_size + oy * out_size + ox]
                    = maximum;
            }
        }
    }
}

int cnn_infer(const uint8_t pixels[784], cnn_workspace *work,
              int64_t scores[10])
{
    for (int i = 0; i < 784; ++i)
        work->input_q8[i] = (int16_t)(pixels[i] + (pixels[i] >= 128));

    convolution(work->input_q8, 28, 1, conv1_weight, conv1_bias,
                work->conv1);
    pool_relu(work->conv1, 24, work->pool1);
    convolution(work->pool1, 12, 3, conv2_weight, conv2_bias,
                work->conv2);
    pool_relu(work->conv2, 8, work->pool2);

    int prediction = 0;
    for (int c = 0; c < 10; ++c) {
        int64_t sum = fc_bias[c];
        for (int i = 0; i < 48; ++i) {
            int32_t product = (int32_t)work->pool2[i]
                            * (int32_t)fc_weight[c * 48 + i];
            sum += product;
        }
        /* The reference/RTL keeps FC scores at scale 65536. */
        scores[c] = sum;
        if (c == 0 || sum > scores[prediction]) prediction = c;
    }
    return prediction;
}
