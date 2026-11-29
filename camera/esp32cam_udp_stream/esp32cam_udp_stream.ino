// ==========================================================
//  UGV ESP32-CAM  -  low-latency UDP/RTP-style JPEG stream
//  Board: AI Thinker ESP32-CAM   Sensor: any (GC2145 OK)
//
//  How it works:
//   1. ESP32 starts Wi-Fi AP "ESP32-CAM-Stream" (IP 192.168.4.1)
//   2. Laptop joins the AP and runs receiver.py
//   3. receiver.py sends "HELLO" to 192.168.4.1:5004 every second
//   4. ESP32 streams frames back to whoever sent HELLO
//      (no hard-coded laptop IP, and Windows Firewall lets the
//       replies in because the laptop started the conversation)
//   5. If no HELLO for 3 s, ESP32 stops sending.
//
//  Packet layout (all big-endian):
//   [0..11]  RTP header (v2, PT 96, seq, timestamp, SSRC, marker on last)
//   [12..15] byte offset of this fragment inside the JPEG
//   [16..19] total JPEG length
//   [20.. ]  JPEG bytes
// ==========================================================

#include "esp_camera.h"
#include "img_converters.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include "esp_timer.h"

// ---------------- Wi-Fi AP ----------------
const char* ap_ssid     = "ESP32-CAM-Stream";
const char* ap_password = "12345678";

const uint16_t STREAM_PORT = 5004;

// ---------------- AI Thinker pins ----------------
#define PWDN_GPIO_NUM   32
#define RESET_GPIO_NUM  -1
#define XCLK_GPIO_NUM    0
#define SIOD_GPIO_NUM   26
#define SIOC_GPIO_NUM   27
#define Y9_GPIO_NUM     35
#define Y8_GPIO_NUM     34
#define Y7_GPIO_NUM     39
#define Y6_GPIO_NUM     36
#define Y5_GPIO_NUM     21
#define Y4_GPIO_NUM     19
#define Y3_GPIO_NUM     18
#define Y2_GPIO_NUM      5
#define VSYNC_GPIO_NUM  25
#define HREF_GPIO_NUM   23
#define PCLK_GPIO_NUM   22

// ---------------- Stream settings ----------------
const uint8_t  RTP_PAYLOAD_TYPE  = 96;
const uint32_t SSRC              = 0x12345678;
const uint16_t MAX_PACKET_SIZE   = 1400;   // < 1472 so no IP fragmentation
const uint16_t RTP_HEADER_SIZE   = 12;
const uint16_t FRAG_HEADER_SIZE  = 8;      // offset + total length
const uint16_t MAX_FRAGMENT_SIZE = MAX_PACKET_SIZE - RTP_HEADER_SIZE - FRAG_HEADER_SIZE;

// Software JPEG quality (only used when sensor has no hardware JPEG,
// e.g. GC2145). Lower = smaller + faster. 30-50 is a good range.
const int SOFT_JPEG_QUALITY = 30;

// Resolution used when the sensor has no hardware JPEG (GC2145).
// Smaller = faster encode + fewer packets = fewer lost frames.
//   FRAMESIZE_QQVGA 160x120  (fastest, most reliable)
//   FRAMESIZE_HQVGA 240x176  (good balance)  <- default
//   FRAMESIZE_QVGA  320x240  (slow with software JPEG)
const framesize_t SOFT_FRAME_SIZE = FRAMESIZE_HQVGA;

const uint8_t WIFI_CHANNEL = 11;   // try 1, 6 or 11 - whichever is least crowded

const uint32_t CLIENT_TIMEOUT_MS = 3000;

// ---------------- State ----------------
WiFiUDP udp;
uint8_t packet[MAX_PACKET_SIZE];          // global: keeps it off the task stack
uint16_t sequenceNumber = 0;
bool useJpeg = true;

IPAddress clientIP;
uint16_t  clientPort  = 0;
bool      haveClient  = false;
uint32_t  lastHelloMs = 0;

// stats
uint32_t statFrames = 0, statBytes = 0, statFails = 0, statStartMs = 0;
uint64_t statGrabUs = 0, statEncUs = 0, statSendUs = 0;

// ==========================================================
// CAMERA
// ==========================================================
bool initializeCamera() {
    camera_config_t config = {};
    config.ledc_channel = LEDC_CHANNEL_0;
    config.ledc_timer   = LEDC_TIMER_0;
    config.pin_d0 = Y2_GPIO_NUM;  config.pin_d1 = Y3_GPIO_NUM;
    config.pin_d2 = Y4_GPIO_NUM;  config.pin_d3 = Y5_GPIO_NUM;
    config.pin_d4 = Y6_GPIO_NUM;  config.pin_d5 = Y7_GPIO_NUM;
    config.pin_d6 = Y8_GPIO_NUM;  config.pin_d7 = Y9_GPIO_NUM;
    config.pin_xclk  = XCLK_GPIO_NUM;
    config.pin_pclk  = PCLK_GPIO_NUM;
    config.pin_vsync = VSYNC_GPIO_NUM;
    config.pin_href  = HREF_GPIO_NUM;
    config.pin_sccb_sda = SIOD_GPIO_NUM;
    config.pin_sccb_scl = SIOC_GPIO_NUM;
    config.pin_pwdn  = PWDN_GPIO_NUM;
    config.pin_reset = RESET_GPIO_NUM;
    config.xclk_freq_hz = 20000000;

    config.pixel_format = PIXFORMAT_JPEG;
    config.frame_size   = FRAMESIZE_VGA;
    config.jpeg_quality = 15;

    if (psramFound()) {
        Serial.println("PSRAM detected");
        config.fb_count    = 2;
        config.fb_location = CAMERA_FB_IN_PSRAM;
        config.grab_mode   = CAMERA_GRAB_LATEST;
    } else {
        Serial.println("No PSRAM detected");
        config.fb_count    = 1;
        config.fb_location = CAMERA_FB_IN_DRAM;
        config.frame_size  = FRAMESIZE_QVGA;
        config.grab_mode   = CAMERA_GRAB_WHEN_EMPTY;
    }

    esp_err_t err = esp_camera_init(&config);

    // Sensors without hardware JPEG (GC2145, PID 0x2145) land here.
    if (err == ESP_ERR_NOT_SUPPORTED) {
        Serial.println("No hardware JPEG -> RGB565 + software JPEG");
        esp_camera_deinit();
        useJpeg = false;
        config.pixel_format = PIXFORMAT_RGB565;
        config.frame_size   = SOFT_FRAME_SIZE;
        if (psramFound()) {
            // 2 buffers + GRAB_LATEST = camera fills the next frame while we
            // encode/send the current one, and we always get the newest frame.
            config.fb_count    = 2;
            config.fb_location = CAMERA_FB_IN_PSRAM;
            config.grab_mode   = CAMERA_GRAB_LATEST;
        } else {
            config.fb_count    = 1;
            config.fb_location = CAMERA_FB_IN_DRAM;
            config.grab_mode   = CAMERA_GRAB_WHEN_EMPTY;
        }
        err = esp_camera_init(&config);
    }

    if (err != ESP_OK) {
        Serial.printf("Camera init failed: 0x%x\n", err);
        return false;
    }

    sensor_t* s = esp_camera_sensor_get();
    Serial.printf("Sensor PID: 0x%x\n", s->id.PID);
    Serial.printf("Camera mode: %s\n", useJpeg ? "Hardware JPEG" : "RGB565 + Software JPEG");

    // Stop the sensor from lowering its frame rate in dim light
    // (long exposure = low FPS). Picture gets a bit darker/noisier instead.
    // (null checks: not every sensor driver implements every setting)
    if (s->set_exposure_ctrl) s->set_exposure_ctrl(s, 1);
    if (s->set_aec2)          s->set_aec2(s, 0);
    if (s->set_gain_ctrl)     s->set_gain_ctrl(s, 1);
    if (s->set_gainceiling)   s->set_gainceiling(s, GAINCEILING_8X);
    return true;
}

// ==========================================================
// CLIENT HANDSHAKE  (laptop sends "HELLO")
// ==========================================================
void checkForClient() {
    int len = udp.parsePacket();
    while (len > 0) {
        char buf[16];
        int n = udp.read((uint8_t*)buf, sizeof(buf) - 1);
        buf[n > 0 ? n : 0] = 0;

        if (strncmp(buf, "HELLO", 5) == 0) {
            IPAddress ip   = udp.remoteIP();
            uint16_t  port = udp.remotePort();
            if (!haveClient || ip != clientIP || port != clientPort) {
                Serial.printf("Client connected: %s:%u\n", ip.toString().c_str(), port);
                statStartMs = millis();
                statFrames = statBytes = statFails = 0;
                statGrabUs = statEncUs = statSendUs = 0;
            }
            clientIP    = ip;
            clientPort  = port;
            haveClient  = true;
            lastHelloMs = millis();
        }
        len = udp.parsePacket();
    }

    if (haveClient && millis() - lastHelloMs > CLIENT_TIMEOUT_MS) {
        Serial.println("Client timed out - pausing stream");
        haveClient = false;
    }
}

// ==========================================================
// SENDING
// ==========================================================
void writeRTPHeader(bool marker, uint32_t timestamp) {
    packet[0] = 0x80;                                   // version 2
    packet[1] = RTP_PAYLOAD_TYPE | (marker ? 0x80 : 0);
    packet[2] = sequenceNumber >> 8;
    packet[3] = sequenceNumber & 0xFF;
    sequenceNumber++;
    packet[4] = timestamp >> 24;  packet[5] = timestamp >> 16;
    packet[6] = timestamp >> 8;   packet[7] = timestamp;
    packet[8] = SSRC >> 24;       packet[9] = SSRC >> 16;
    packet[10] = SSRC >> 8;       packet[11] = SSRC;
}

// Sending UDP faster than Wi-Fi can drain makes lwIP run out of
// buffers (endPacket fails, errno 12 ENOMEM). The old code gave up on
// the whole frame at that point. Here we wait briefly and retry.
bool sendPacket(size_t len) {
    // Few, short retries: if the link is bad, give up on this frame
    // quickly and send a fresh one instead of falling further behind.
    for (int attempt = 0; attempt < 3; attempt++) {
        if (udp.beginPacket(clientIP, clientPort) &&
            udp.write(packet, len) == len &&
            udp.endPacket()) {
            return true;
        }
        delay(1);
    }
    return false;
}

bool sendFrame(const uint8_t* jpeg, size_t jpegLen) {
    if (!jpeg || jpegLen == 0) return false;

    uint32_t timestamp = (uint32_t)((esp_timer_get_time() * 90ULL) / 1000ULL);  // 90 kHz
    size_t offset = 0;

    while (offset < jpegLen) {
        size_t frag = min((size_t)MAX_FRAGMENT_SIZE, jpegLen - offset);
        bool last = (offset + frag == jpegLen);

        writeRTPHeader(last, timestamp);

        packet[12] = offset >> 24;  packet[13] = offset >> 16;
        packet[14] = offset >> 8;   packet[15] = offset;
        packet[16] = jpegLen >> 24; packet[17] = jpegLen >> 16;
        packet[18] = jpegLen >> 8;  packet[19] = jpegLen;

        memcpy(packet + RTP_HEADER_SIZE + FRAG_HEADER_SIZE, jpeg + offset, frag);

        if (!sendPacket(RTP_HEADER_SIZE + FRAG_HEADER_SIZE + frag)) return false;
        offset += frag;
    }
    return true;
}

void captureAndTransmit() {
    int64_t t0 = esp_timer_get_time();
    camera_fb_t* fb = esp_camera_fb_get();
    if (!fb) {
        Serial.println("Camera capture failed");
        return;
    }
    int64_t t1 = esp_timer_get_time();

    uint8_t* jpeg = nullptr;
    size_t jpegLen = 0;
    bool mustFree = false;

    if (useJpeg) {
        jpeg = fb->buf;
        jpegLen = fb->len;
    } else {
        if (!frame2jpg(fb, SOFT_JPEG_QUALITY, &jpeg, &jpegLen)) {
            Serial.println("JPEG conversion failed");
            esp_camera_fb_return(fb);
            return;
        }
        mustFree = true;
        // Give the raw buffer back to the driver right away so it can
        // start capturing the next frame while we transmit.
        esp_camera_fb_return(fb);
        fb = nullptr;
    }
    int64_t t2 = esp_timer_get_time();

    bool ok = sendFrame(jpeg, jpegLen);
    int64_t t3 = esp_timer_get_time();

    if (mustFree) free(jpeg);
    if (fb) esp_camera_fb_return(fb);

    if (ok) { statFrames++; statBytes += jpegLen; }
    else    { statFails++; }
    statGrabUs += t1 - t0;  statEncUs += t2 - t1;  statSendUs += t3 - t2;

    // Print stats every 2 s so you can see where the time goes.
    uint32_t now = millis();
    if (now - statStartMs >= 2000) {
        uint32_t n = statFrames + statFails;
        if (n == 0) n = 1;
        Serial.printf("FPS %.1f | avg %u B | grab %u ms, encode %u ms, send %u ms | failed %u\n",
                      statFrames * 1000.0f / (now - statStartMs),
                      statFrames ? statBytes / statFrames : 0,
                      (uint32_t)(statGrabUs / n / 1000),
                      (uint32_t)(statEncUs  / n / 1000),
                      (uint32_t)(statSendUs / n / 1000),
                      statFails);
        statStartMs = now;
        statFrames = statBytes = statFails = 0;
        statGrabUs = statEncUs = statSendUs = 0;
    }
}

// ==========================================================
// SETUP / LOOP
// ==========================================================
void setup() {
    Serial.begin(115200);
    Serial.println();
    Serial.println("==============================");
    Serial.println("   UGV ESP32-CAM UDP STREAM");
    Serial.println("==============================");

    if (!initializeCamera()) return;

    WiFi.mode(WIFI_AP);
    // channel, hidden=0, max 1 client (only the laptop -> less airtime wasted)
    if (!WiFi.softAP(ap_ssid, ap_password, WIFI_CHANNEL, 0, 1)) {
        Serial.println("Wi-Fi AP startup failed");
        return;
    }
    WiFi.setSleep(false);                  // after the AP is up, otherwise it may not apply
    WiFi.setTxPower(WIFI_POWER_19_5dBm);   // maximum range

    udp.begin(STREAM_PORT);

    Serial.printf("AP: %s   ESP32 IP: %s\n", ap_ssid, WiFi.softAPIP().toString().c_str());
    Serial.printf("Listening for HELLO on UDP %u\n", STREAM_PORT);
    Serial.println("Run receiver.py on the laptop.");
    Serial.println("==============================");
}

void loop() {
    checkForClient();
    if (!haveClient) {
        delay(20);
        return;
    }
    captureAndTransmit();
}
