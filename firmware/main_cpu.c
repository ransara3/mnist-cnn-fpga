#include <stdint.h>
#include "cnn_sw.h"

#define REG32(address) (*(volatile uint32_t *)(uintptr_t)(address))
#define UART_DATA       REG32(0x10000000u)
#define UART_CONTROL    REG32(0x10000004u)
#define CLOCK_COUNTER   REG32(0x20000000u)
#define ACC_CONTROL     REG32(0x30000000u)
#define ACC_PIXEL_ADDR  REG32(0x30000004u)
#define ACC_PIXEL_DATA  REG32(0x30000008u)
#define ACC_PREDICTION  REG32(0x3000000cu)
#define ACC_CYCLES      REG32(0x30000010u)
#define LED_STATUS      REG32(0x40000000u)
#define BUTTON_EVENTS   REG32(0x50000000u)

static uint8_t pixels[784];
static cnn_workspace workspace;
static int64_t scores[10];
static uint32_t last_core_cycles, generation, run_id;
static uint16_t image_checksum;
static uint8_t image_valid;

typedef struct { uint32_t cycles, core; uint8_t prediction; } result;

static int poll_byte(void)
{
    uint32_t value = UART_DATA;
    return (value & (1u << 15)) ? (int)(value & 255u) : -1;
}
static uint8_t receive_byte(void)
{
    int value;
    do { value = poll_byte(); } while (value < 0);
    return (uint8_t)value;
}
static void send_byte(uint8_t value)
{
    while ((UART_CONTROL >> 16) == 0) { }
    UART_DATA = value;
}
static void send_u32(uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i) send_byte((uint8_t)(value >> (8 * i)));
}
static void put32(uint8_t *buffer, uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i) buffer[i] = (uint8_t)(value >> (8 * i));
}
static uint16_t crc_byte(uint16_t crc, uint8_t value)
{
    crc ^= (uint16_t)value << 8;
    for (unsigned i = 0; i < 8; ++i)
        crc = (uint16_t)((crc & 0x8000u) ? ((uint32_t)crc << 1) ^ 0x1021u : (uint32_t)crc << 1);
    return crc;
}
/* Framed GUI events: A5 5A type length payload CRC16-CCITT-FALSE (LE).
   CRC covers type, length and payload. Legacy CLI responses stay unchanged. */
static void send_frame(uint8_t type, const uint8_t *payload, uint8_t length)
{
    uint16_t crc = crc_byte(crc_byte(0xffffu, type), length);
    send_byte(0xa5u); send_byte(0x5au); send_byte(type); send_byte(length);
    for (unsigned i = 0; i < length; ++i) {
        send_byte(payload[i]); crc = crc_byte(crc, payload[i]);
    }
    send_byte((uint8_t)crc); send_byte((uint8_t)(crc >> 8));
}
static void upload_image(void)
{
    image_valid = 0; image_checksum = 0; LED_STATUS = 0;
    send_byte('R');
    for (unsigned i = 0; i < 784; ++i) {
        uint8_t p = receive_byte(); pixels[i] = p;
        image_checksum = (uint16_t)(image_checksum + p);
        if ((i & 31u) == 31u || i == 783u) send_byte('A');
    }
    ++generation; image_valid = 1; BUTTON_EVENTS = 7;
    LED_STATUS = 0x20u;
}
static result infer(uint8_t mode)
{
    result value;
    LED_STATUS = 0x20u;
    uint32_t begin = CLOCK_COUNTER;
    if (mode == 2) {
        for (unsigned i = 0; i < 784; ++i) {
            ACC_PIXEL_ADDR = i; ACC_PIXEL_DATA = pixels[i];
        }
        ACC_CONTROL = 1;
        while ((ACC_CONTROL & 2u) == 0) { }
        value.prediction = (uint8_t)(ACC_PREDICTION & 15u);
    } else value.prediction = (uint8_t)cnn_infer(pixels, &workspace, scores);
    uint32_t end = CLOCK_COUNTER;
    value.cycles = end - begin;
    value.core = mode == 2 ? ACC_CYCLES : 0;
    last_core_cycles = value.core;
    LED_STATUS = 0x30u | value.prediction;
    return value;
}
static void gui_run(uint8_t modes, uint8_t trigger)
{
    uint8_t payload[20];
    if (!image_valid || modes == 0 || modes > 3) {
        put32(payload, generation); payload[4] = image_valid ? 2 : 1;
        send_frame('X', payload, 5); return;
    }
    BUTTON_EVENTS = 7; ++run_id;
    put32(payload, generation); payload[4] = modes; payload[5] = trigger;
    put32(payload + 6, run_id); send_frame('S', payload, 10);
    for (uint8_t mode = 1; mode <= 2; ++mode) {
        if ((modes & mode) == 0) continue;
        result value = infer(mode);
        put32(payload, generation); put32(payload + 4, run_id);
        payload[8] = mode; payload[9] = value.prediction;
        put32(payload + 10, value.cycles); put32(payload + 14, value.core);
        payload[18] = (uint8_t)image_checksum; payload[19] = (uint8_t)(image_checksum >> 8);
        send_frame('F', payload, 20);
    }
    put32(payload, generation); put32(payload + 4, run_id); payload[8] = modes;
    send_frame('E', payload, 9);
    BUTTON_EVENTS = 7; /* Presses while busy do not queue another inference. */
}
int main(void)
{
    uint8_t accelerated = 0;
    LED_STATUS = 0; BUTTON_EVENTS = 7;
    for (;;) {
        int command = poll_byte();
        if (command < 0) {
            uint32_t keys = BUTTON_EVENTS;
            if (keys) {
                BUTTON_EVENTS = keys;
                uint8_t modes = (keys & 4u) ? 3 : ((keys & 2u) ? 2 : 1);
                gui_run(modes, 1); // Physical board trigger.
            }
            continue;
        }
        if (command == 'P') send_byte('K');
        else if (command == 'V') { send_byte('V'); send_byte(3); }
        else if (command == 'C') { accelerated = 0; send_byte('c'); }
        else if (command == 'H') { accelerated = 1; send_byte('h'); }
        else if (command == 'T') { send_byte('T'); send_u32(last_core_cycles); }
        else if (command == 'U') {
            upload_image();
            send_byte('U'); send_byte((uint8_t)image_checksum);
            send_byte((uint8_t)(image_checksum >> 8)); send_u32(generation);
        } else if (command == 'G') gui_run(receive_byte(), 0);
        else if (command == 'I') {
            upload_image();
            result value = infer(accelerated ? 2 : 1);
            send_byte('D'); send_byte(value.prediction); send_u32(value.cycles);
            send_byte((uint8_t)image_checksum); send_byte((uint8_t)(image_checksum >> 8));
            BUTTON_EVENTS = 7;
        }
    }
}
