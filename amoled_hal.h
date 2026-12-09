#pragma once
#include <Arduino.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <Arduino_GFX_Library.h>
#include <SensorQMI8658.hpp>

#include <XPowersLib.h>

// --- Waveshare ESP32-S3-Touch-AMOLED-2.06 Pinout ---
#define WS_LCD_CS     12
#define WS_LCD_SCK    11
#define WS_LCD_D0     4
#define WS_LCD_D1     5
#define WS_LCD_D2     6
#define WS_LCD_D3     7
#define WS_LCD_RST    8

#define WS_I2C_SDA    15
#define WS_I2C_SCL    14
#define WS_TP_INT     38
#define WS_TP_RST     9
#define WS_FT3168_ADDR 0x38

static XPowersAXP2101 ws_pmu;

static void wsInit206Power() {
    Wire.begin(WS_I2C_SDA, WS_I2C_SCL);
    if (ws_pmu.begin(Wire, AXP2101_SLAVE_ADDRESS, WS_I2C_SDA, WS_I2C_SCL)) {
        ws_pmu.setALDO1Voltage(1800); ws_pmu.enableALDO1();
        ws_pmu.setALDO2Voltage(2800); ws_pmu.enableALDO2();
        ws_pmu.setALDO3Voltage(3300); ws_pmu.enableALDO3();
        ws_pmu.setALDO4Voltage(3300); ws_pmu.enableALDO4();
        ws_pmu.setBLDO1Voltage(1800); ws_pmu.enableBLDO1();
        ws_pmu.setBLDO2Voltage(3300); ws_pmu.enableBLDO2();
        delay(30);
    }
    pinMode(WS_TP_RST, OUTPUT);
    digitalWrite(WS_TP_RST, LOW); delay(10);
    digitalWrite(WS_TP_RST, HIGH); delay(50);
}

// --- CO5300 QSPI Display (410x502 native with 22px column offset) ---
static Arduino_DataBus *ws_bus = new Arduino_ESP32QSPI(
    WS_LCD_CS, WS_LCD_SCK, WS_LCD_D0, WS_LCD_D1, WS_LCD_D2, WS_LCD_D3
);
static Arduino_GFX *ws_gfx = new Arduino_CO5300(
    ws_bus, WS_LCD_RST, 0 /* rotation */, 410, 502,
    22 /* col_offset1 */, 0 /* row_offset1 */, 22 /* col_offset2 */, 0 /* row_offset2 */
);

// --- Colors (RGB565) ---
static uint16_t ws_mochiColor = 0x07FF; // Neon Cyan
static uint16_t ws_bgColor    = 0x0000; // Pure OLED Black

// --- U8G2_NULL(U8G2_R0) + Real 1024-byte Buffer -> Fast Even-Aligned CO5300 Blitter ---
static uint8_t ws_u8g2_buf[1024];

class MochiAMOLED : public U8G2_NULL {
public:
    MochiAMOLED() : U8G2_NULL(U8G2_R0) {
        u8g2.tile_buf_ptr = ws_u8g2_buf;
        u8g2.tile_buf_height = 8;
        u8g2.pixel_buf_width = 128;
        u8g2.pixel_buf_height = 64;
    }

    bool begin() {
        static bool ws_started = false;
        if (ws_started) return true;
        ws_started = true;
        U8G2_NULL::begin();
        u8g2.tile_buf_ptr = ws_u8g2_buf;
        u8g2.tile_buf_height = 8;
        u8g2.pixel_buf_width = 128;
        u8g2.pixel_buf_height = 64;
        wsInit206Power();
        ws_gfx->begin();
        ((Arduino_CO5300 *)ws_gfx)->displayOn();
        ((Arduino_CO5300 *)ws_gfx)->setBrightness(255);
        ws_gfx->setRotation(0); // 410 x 502 portrait
        ws_gfx->fillScreen(0x0000);
        ws_gfx->drawRect(10, 152, 388, 196, ws_mochiColor);
        ws_gfx->flush();
        memset(ws_u8g2_buf, 0, sizeof(ws_u8g2_buf));
        return true;
    }

    void clearBuffer() {
        memset(ws_u8g2_buf, 0, sizeof(ws_u8g2_buf));
    }

    void setContrast(uint8_t value) {
        ((Arduino_CO5300 *)ws_gfx)->setBrightness(value);
    }

    void sendBuffer() {
        const int offsetX = 12;
        const int offsetY = 154;

        ws_gfx->startWrite();
        for (int y = 0; y < 64; y++) {
            int tileRow = y >> 3;
            uint8_t bitMask = 1 << (y & 7);
            const uint8_t *rowPtr = ws_u8g2_buf + (tileRow * 128);
            int py = offsetY + (y * 3);

            int x = 0;
            while (x < 128) {
                bool on = (rowPtr[x] & bitMask) != 0;
                int runStart = x;
                while (x < 128 && ((rowPtr[x] & bitMask) != 0) == on) {
                    x++;
                }
                int rx = offsetX + (runStart * 3);
                int rw = (x - runStart) * 3;
                if (rx & 1) { rx--; rw++; }
                if (rw & 1) { rw++; }
                ws_gfx->writeFillRect(rx, py, rw, 3, on ? ws_mochiColor : ws_bgColor);
            }
        }
        ws_gfx->endWrite();
        ws_gfx->flush();
    }
};

// --- QMI8658 Shim matching SparkFun MMA8452Q API ---
#ifndef SCALE_2G
#define SCALE_2G 2
#endif
#ifndef ODR_50
#define ODR_50 50
#endif

class WaveshareAccelShim {
public:
    float cx = 0.0f;
    float cy = 0.0f;
    float cz = 1.0f;
    SensorQMI8658 qmi;
    IMUdata accData;
    bool initialized = false;

    bool begin(TwoWire &wirePort = Wire, uint8_t addr = 0x1C) {
        wirePort.begin(WS_I2C_SDA, WS_I2C_SCL);
        if (qmi.begin(wirePort, QMI8658_L_SLAVE_ADDRESS, WS_I2C_SDA, WS_I2C_SCL) ||
            qmi.begin(wirePort, QMI8658_H_SLAVE_ADDRESS, WS_I2C_SDA, WS_I2C_SCL)) {
            qmi.configAccelerometer(
                SensorQMI8658::ACC_RANGE_4G,
                SensorQMI8658::ACC_ODR_125Hz,
                SensorQMI8658::LPF_MODE_0
            );
            qmi.enableAccelerometer();
            initialized = true;
            return true;
        }
        return false;
    }

    void setScale(int s) {}
    void setDataRate(int r) {}

    void read() {
        if (!initialized) return;
        if (qmi.getDataReady()) {
            if (qmi.getAccelerometer(accData.x, accData.y, accData.z)) {
                cx = accData.x;
                cy = accData.y;
                cz = accData.z;
            }
        }
    }
};

// --- FT3168 Touch Shim (Returns 4095 when touched, 0 when released) ---
inline int wsReadTouchAnalog() {
    Wire.beginTransmission(WS_FT3168_ADDR);
    Wire.write(0x02); // TD_STATUS register
    if (Wire.endTransmission(false) != 0) return 0;

    Wire.requestFrom(WS_FT3168_ADDR, 1);
    if (Wire.available()) {
        uint8_t touches = Wire.read() & 0x0F;
        return (touches > 0) ? 4095 : 0;
    }
    return 0;
}
