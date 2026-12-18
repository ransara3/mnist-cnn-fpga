#ifndef CNN_SW_H
#define CNN_SW_H
#include <stdint.h>
/* Caller owns scratch memory; no heap or operating system is required. */
typedef struct {
    int16_t input_q8[784];
    int16_t conv1[1728];
    int16_t pool1[432];
    int16_t conv2[192];
    int16_t pool2[48];
} cnn_workspace;
int cnn_infer(const uint8_t pixels[784], cnn_workspace *work,
              int64_t scores[10]);
#endif
