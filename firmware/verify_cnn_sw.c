/* Host-only test program; this file is not linked into FPGA firmware. */
#include "cnn_sw.h"
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>

static cnn_workspace work;
static int64_t scores[10];
static unsigned checked;

static FILE *open_vector(int digit, const char *name)
{
    char path[160];
    snprintf(path, sizeof(path), "vectors/digit_%d/%s.mem", digit, name);
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "Cannot open %s\n", path); exit(1); }
    return f;
}

static void check_layer(int digit, const char *name,
                        const int16_t *actual, int count)
{
    FILE *f = open_vector(digit, name);
    for (int i = 0; i < count; ++i) {
        unsigned raw;
        if (fscanf(f, "%x", &raw) != 1 || raw > 65535U) {
            fprintf(stderr, "Invalid %s[%d]\n", name, i); exit(1);
        }
        int expected = raw >= 32768U ? (int)raw - 65536 : (int)raw;
        if (actual[i] != expected) {
            fprintf(stderr, "FAIL digit %d %s[%d]: got %d expected %d\n",
                    digit, name, i, actual[i], expected); exit(1);
        }
        ++checked;
    }
    fclose(f);
}

int main(void)
{
    for (int digit = 0; digit < 10; ++digit) {
        uint8_t pixels[784];
        FILE *f = open_vector(digit, "pixels");
        for (int i = 0; i < 784; ++i) {
            unsigned raw;
            if (fscanf(f, "%x", &raw) != 1 || raw > 255U) return 1;
            pixels[i] = (uint8_t)raw;
        }
        fclose(f);
        int prediction = cnn_infer(pixels, &work, scores);
        check_layer(digit, "input_q8", work.input_q8, 784);
        check_layer(digit, "conv1", work.conv1, 1728);
        check_layer(digit, "pool1", work.pool1, 432);
        check_layer(digit, "conv2", work.conv2, 192);
        check_layer(digit, "pool2", work.pool2, 48);
        f = open_vector(digit, "scores");
        int expected_prediction = 0;
        int64_t best = 0;
        for (int c = 0; c < 10; ++c) {
            unsigned long long raw;
            if (fscanf(f, "%llx", &raw) != 1 || raw >= (1ULL << 40))
                return 1;
            int64_t expected = (int64_t)raw;
            if (raw >= (1ULL << 39)) expected -= (1LL << 40);
            if (scores[c] != expected) {
                fprintf(stderr, "FAIL digit %d score %d: got %lld expected %lld\n",
                        digit, c, (long long)scores[c], (long long)expected);
                return 1;
            }
            if (c == 0 || expected > best) {
                best = expected; expected_prediction = c;
            }
            ++checked;
        }
        fclose(f);
        if (prediction != expected_prediction) return 1;
        printf("PASS image label %d: prediction=%d; all layers and scores match\n",
               digit, prediction);
    }
    printf("C CNN VALIDATION PASSED: 10 images, %u values checked\n", checked);
    return 0;
}
