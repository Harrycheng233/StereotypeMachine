// STEP 11 - SCREEN CAMERA  (button + buzzer + 1.54" square screen)
//
// The little screen is a live viewfinder. Press the button -> beep, the photo FREEZES on the
// screen for 4 seconds with "SCAN #1", then the live view comes back.
// Wi-Fi is optional: if it connects, the web page from Step 10 still works too.
//
// BEFORE UPLOADING (one time): install the screen library
//   Sketch > Include Library > Manage Libraries... > search  GFX Library for Arduino
//   (by Moon On Our Nation) > Install
//
// Wires:
//   button: GPIO1 + GND          buzzer: GPIO21 -> buzzer +, buzzer - -> GND
//   screen (pins left to right on the 1.54" board):
//     GND->GND  VCC->3V3 (NOT 5V)  SCL->41  SDA->42  RES->38  DC->39  CS->40  BLK->2
//
// Arduino IDE settings: Board "ESP32S3 Dev Module", PSRAM "OPI PSRAM",
// Flash Size "8MB", Partition Scheme "8M with spiffs (3MB APP/1.5MB SPIFFS)".

#include "esp_camera.h"
#include "img_converters.h"
#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include <Arduino_GFX_Library.h>

// ------------------------------------------------------------------
// 1) WIFI (optional - leave as is to use the box with no Wi-Fi)
// ------------------------------------------------------------------

#include "wifi_config.h"

// ------------------------------------------------------------------
// 2) BUTTON + BUZZER PINS
// ------------------------------------------------------------------
const int BUTTON_PIN = 1;
const int BUZZER_PIN = 21;
const bool USE_BUZZER = true;
const int BUZZER_ON  = HIGH;
const int BUZZER_OFF = (BUZZER_ON == HIGH) ? LOW : HIGH;

// ------------------------------------------------------------------
// 3) SCREEN PINS (1.54" 240 x 240 IPS LCD, ST7789 chip)
// ------------------------------------------------------------------
const int TFT_BL   = 2;    // screen pin BLK (backlight). The board's tiny LED lights up too - that's fine
const int TFT_MOSI = 42;   // screen pin SDA
const int TFT_SCK  = 41;   // screen pin SCL
const int TFT_CS   = 40;   // screen pin CS
const int TFT_DC   = 39;   // screen pin DC
const int TFT_RST  = 38;   // screen pin RES
const int SCREEN_W = 240;
const int SCREEN_H = 240;

Arduino_DataBus* bus = new Arduino_ESP32SPI(TFT_DC, TFT_CS, TFT_SCK, TFT_MOSI, GFX_NOT_DEFINED);
// The square screen's chip is really 240 x 320, so it needs an 80-pixel shift when it is turned.
Arduino_GFX* gfx = new Arduino_ST7789(bus, TFT_RST, 0 /*rotation*/, true /*IPS*/,
                                      SCREEN_W, SCREEN_H, 0, 0, 0, 80);
// How the screen is mounted: 0, 1, 2 or 3 quarter turns. Tap "Turn screen" on the web page
// to change it. It turns only the screen (picture + words), never the web photo.
int screenTurn = 0;

// ------------------------------------------------------------------
// 4) TURN THE PHOTO  (tap "Turn photo" on the web page, or change this number: 0/90/180/270)
//    Each tap turns the picture 90 degrees and the board remembers it after unplugging.
// ------------------------------------------------------------------
int rotateDegrees = 0;
Preferences prefs;

// Camera pins for the Freenove ESP32-S3 WROOM (official "CAMERA_MODEL_ESP32S3_EYE" set)
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  15
#define SIOD_GPIO_NUM  4
#define SIOC_GPIO_NUM  5
#define Y2_GPIO_NUM    11
#define Y3_GPIO_NUM    9
#define Y4_GPIO_NUM    8
#define Y5_GPIO_NUM    10
#define Y6_GPIO_NUM    12
#define Y7_GPIO_NUM    18
#define Y8_GPIO_NUM    17
#define Y9_GPIO_NUM    16
#define VSYNC_GPIO_NUM 6
#define HREF_GPIO_NUM  7
#define PCLK_GPIO_NUM  13

WebServer server(80);

uint8_t* lastPhoto = nullptr;   // latest scan as JPEG (for the web page / laptop / AI)
size_t lastPhotoLen = 0;
int scanCount = 0;
bool busy = false;
bool cameraOK = false;
bool wifiOK = false;
bool screenOK = false;
uint16_t* screenBuf = nullptr;  // one screen-full of pixels
unsigned long frozenUntil = 0;  // keep the scan photo on screen until this time
unsigned long lastPreview = 0;

// ---------------- little helpers ----------------
void beep(int ms) {
  if (!USE_BUZZER) { delay(ms); return; }
  digitalWrite(BUZZER_PIN, BUZZER_ON);
  delay(ms);
  digitalWrite(BUZZER_PIN, BUZZER_OFF);
}

void* bigAlloc(size_t n) { return psramFound() ? ps_malloc(n) : malloc(n); }

// ---------------- screen ----------------
void screenText(const char* line1, const char* line2) {
  if (!screenOK) return;
  gfx->fillScreen(0x0000);
  gfx->setTextColor(0xFFFF);
  gfx->setTextSize(2);
  gfx->setCursor(12, 110);
  gfx->println(line1);
  gfx->setCursor(12, 140);
  gfx->println(line2);
}

void screenBanner(const char* text) {
  if (!screenOK) return;
  gfx->fillRect(0, SCREEN_H - 34, SCREEN_W, 34, 0x0000);
  gfx->setTextColor(0xFFE0);   // yellow
  gfx->setTextSize(2);
  gfx->setCursor(10, SCREEN_H - 26);
  gfx->print(text);
}

// Draws a raw camera picture on the screen, turned like the saved photo, cropped to fit.
void showFrame(camera_fb_t* fb) {
  if (!screenOK || !screenBuf || fb->format != PIXFORMAT_RGB565) return;
  int w = fb->width, h = fb->height;
  int deg = rotateDegrees;
  int nw = (deg == 90 || deg == 270) ? h : w;
  int nh = (deg == 90 || deg == 270) ? w : h;
  int outW = min(nw, SCREEN_W);
  int outH = min(nh, SCREEN_H);
  int offX = (nw - outW) / 2;
  int offY = (nh - outH) / 2;
  const uint16_t* src = (const uint16_t*)fb->buf;
  for (int oy = 0; oy < outH; oy++) {
    int ry = oy + offY;
    for (int ox = 0; ox < outW; ox++) {
      int rx = ox + offX, sx, sy;
      if (deg == 90)       { sx = ry;         sy = h - 1 - rx; }
      else if (deg == 180) { sx = w - 1 - rx; sy = h - 1 - ry; }
      else if (deg == 270) { sx = w - 1 - ry; sy = rx; }
      else                 { sx = rx;         sy = ry; }
      uint16_t p = src[sy * w + sx];
      screenBuf[oy * outW + ox] = (uint16_t)((p >> 8) | (p << 8));   // camera bytes come swapped
    }
  }
  gfx->draw16bitRGBBitmap((SCREEN_W - outW) / 2, (SCREEN_H - outH) / 2, screenBuf, outW, outH);
}

// ---------------- camera ----------------
bool startCamera() {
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
  config.xclk_freq_hz = 10000000;
  config.pixel_format = PIXFORMAT_RGB565;      // raw pictures: the screen needs them anyway
  config.frame_size   = FRAMESIZE_QVGA;        // 320 x 240
  config.fb_count     = 1;
  config.fb_location  = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;
  if (!psramFound()) Serial.println("WARNING: PSRAM is OFF. In Tools set PSRAM to 'OPI PSRAM'.");

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera error code 0x%x\n", err);
    return false;
  }
  sensor_t* s = esp_camera_sensor_get();
  Serial.printf("Camera chip id: 0x%x\n", s->id.PID);
  return true;
}

// Turns a raw (RGB565) picture by 90/180/270 degrees clockwise, then makes a JPEG.
bool rotatedJpeg(camera_fb_t* fb, int deg, uint8_t** out, size_t* outLen) {
  int w = fb->width, h = fb->height;
  uint16_t* src = (uint16_t*)fb->buf;
  uint16_t* dst = (uint16_t*)bigAlloc((size_t)w * h * 2);
  if (!dst) return false;
  int nw = (deg == 180) ? w : h;
  int nh = (deg == 180) ? h : w;
  for (int y = 0; y < h; y++) {
    for (int x = 0; x < w; x++) {
      int nx, ny;
      if (deg == 90)       { nx = h - 1 - y; ny = x; }
      else if (deg == 270) { nx = y;         ny = w - 1 - x; }
      else                 { nx = w - 1 - x; ny = h - 1 - y; }
      dst[ny * nw + nx] = src[y * w + x];
    }
  }
  bool ok = fmt2jpg((uint8_t*)dst, (size_t)w * h * 2, nw, nh, PIXFORMAT_RGB565, 80, out, outLen);
  free(dst);
  return ok;
}

// Takes one photo: shows it frozen on the screen and keeps a JPEG copy.
bool takeScan() {
  if (!cameraOK || busy) return false;
  busy = true;
  beep(80);

  camera_fb_t* old = esp_camera_fb_get();     // throw away an old picture so the scan is fresh
  if (old) esp_camera_fb_return(old);
  camera_fb_t* fb = esp_camera_fb_get();
  bool ok = false;
  if (fb) {
    showFrame(fb);                             // freeze this picture on the screen
    uint8_t* jpg = nullptr;
    size_t jpgLen = 0;
    if (rotateDegrees == 90 || rotateDegrees == 180 || rotateDegrees == 270) {
      if (!rotatedJpeg(fb, rotateDegrees, &jpg, &jpgLen)) { jpg = nullptr; jpgLen = 0; }
    } else {
      if (!frame2jpg(fb, 80, &jpg, &jpgLen)) { jpg = nullptr; jpgLen = 0; }
    }
    esp_camera_fb_return(fb);
    if (jpg) {
      if (lastPhoto) free(lastPhoto);
      lastPhoto = jpg;
      lastPhotoLen = jpgLen;
      scanCount++;
      ok = true;
    }
  }

  if (ok) {
    char label[24];
    snprintf(label, sizeof(label), "SCAN #%d", scanCount);
    screenBanner(label);
    frozenUntil = millis() + 4000;             // keep the photo on screen for 4 seconds
    Serial.printf("SCAN #%d done (%u bytes)\n", scanCount, (unsigned)lastPhotoLen);
    delay(60); beep(60);                       // two short beeps = success
  } else {
    screenText("Scan failed", "Press again");
    frozenUntil = millis() + 2000;
    Serial.println("SCAN FAILED - the camera did not give a picture.");
    beep(600);
  }
  busy = false;
  return ok;
}

// ---------------- web pages (only used when Wi-Fi works) ----------------
// The web page, stored as normal text lines (so Arduino does not mistake its JavaScript for C++)
const char HOME_PAGE[] =
  "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">\n"
  "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
  "<title>Stereotype Machine</title>\n"
  "<link rel=\"stylesheet\" href=\"https://fonts.googleapis.com/css2\?family=Bitter:wght@600;700&family=Source+Sans+3:wght@400;600;700&display=swap\">\n"
  "<style>\n"
  ":root{--navy:#162e51;--blue:#1a4480;--action:#005ea2;--ink:#1b1b1b;--muted:#565c65;--line:#dfe1e2;--wash:#f0f0f0;--sky:#e1f3f8;--gold:#ffbe2e;--red:#b50909;--green:#00a91c}\n"
  "*{box-sizing:border-box}\n"
  "[hidden]{display:none!important}\n"
  "body{margin:0;font-family:\"Source Sans 3\",\"Source Sans Pro\",system-ui,-apple-system,Helvetica,Arial,sans-serif;color:var(--ink);background:#fff;font-size:17px;line-height:1.5}\n"
  "h1,h2{font-family:Bitter,Georgia,\"Times New Roman\",serif;margin:0;line-height:1.15}\n"
  "a{color:var(--action)}\n"
  ":focus-visible{outline:3px solid #2491ff;outline-offset:2px}\n"
  ".wrap{max-width:1100px;margin:0 auto;padding-left:20px;padding-right:20px}\n"
  ".banner{background:var(--wash);font-size:13px}\n"
  ".banner .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding-top:5px;padding-bottom:5px}\n"
  ".banner button{background:none;border:0;padding:0;color:var(--action);text-decoration:underline;font:inherit;cursor:pointer}\n"
  ".banner .more{padding-top:4px;padding-bottom:12px;color:var(--muted);font-size:15px}\n"
  "header.site{background:var(--navy);color:#fff}\n"
  ".head{display:flex;align-items:center;justify-content:space-between;gap:16px 24px;flex-wrap:wrap;padding-top:22px;padding-bottom:22px}\n"
  ".brand{display:flex;align-items:center;gap:14px;color:#fff;text-decoration:none}\n"
  ".mark{font:700 36px/1 Bitter,Georgia,serif;letter-spacing:-1px;padding-right:14px;border-right:1px solid rgba(255,255,255,.55)}\n"
  ".brand-text{font-family:Bitter,Georgia,serif;font-size:17px;line-height:1.2}\n"
  ".appeal{background:var(--red);color:#fff;border:0;padding:9px 16px;font:600 15px \"Source Sans 3\",system-ui,sans-serif;cursor:pointer;border-radius:4px}\n"
  ".appeal:hover{background:#8b0a03}\n"
  "nav.main{border-top:1px solid rgba(255,255,255,.35)}\n"
  "nav.main .wrap{display:flex;gap:10px 30px;flex-wrap:wrap;padding-top:12px;padding-bottom:12px}\n"
  "nav.main a{color:#fff;font-weight:700;text-decoration:none}\n"
  "nav.main a:hover{text-decoration:underline}\n"
  ".appeal-note{background:#f4e3db;border-bottom:4px solid var(--red)}\n"
  ".appeal-note .wrap{padding-top:12px;padding-bottom:12px}\n"
  ".hero{background:linear-gradient(110deg,var(--navy) 0%,var(--blue) 100%);color:#fff;padding:44px 0 56px}\n"
  ".hero .wrap{display:grid;grid-template-columns:1.15fr .85fr;gap:40px;align-items:start}\n"
  "@media(max-width:820px){.hero .wrap{grid-template-columns:1fr}}\n"
  ".eyebrow{display:inline-block;font:700 20px Bitter,Georgia,serif;border-top:1px solid #fff;border-bottom:1px solid #fff;padding:8px 0;margin-bottom:24px}\n"
  ".hero h1{font-size:clamp(32px,5vw,50px)}\n"
  ".hero p{max-width:32em;font-size:19px;margin:18px 0 28px}\n"
  ".actions{display:flex;gap:12px;flex-wrap:wrap}\n"
  ".btn{font:700 17px \"Source Sans 3\",system-ui,sans-serif;padding:12px 22px;border-radius:4px;border:2px solid transparent;cursor:pointer}\n"
  ".btn-primary{background:var(--action);color:#fff}\n"
  ".btn-primary:hover{background:var(--blue)}\n"
  ".btn-outline{background:transparent;color:#fff;border-color:#fff}\n"
  ".btn-outline:hover{background:rgba(255,255,255,.12)}\n"
  ".btn:disabled{opacity:.6;cursor:wait}\n"
  ".card{background:#fff;color:var(--ink);border-radius:4px;padding:22px}\n"
  ".card h2{font-size:22px}\n"
  ".recline{color:var(--muted);font-size:15px;margin:4px 0 14px}\n"
  ".photo{background:var(--wash);border:1px solid var(--line);aspect-ratio:3/4;display:grid;place-items:center;color:var(--muted);text-align:center;overflow:hidden}\n"
  ".photo img{width:100%;height:100%;object-fit:contain;background:#000;display:none}\n"
  ".seg{display:flex;border:2px solid var(--action);border-radius:4px;overflow:hidden;margin-bottom:16px}\n"
  ".seg button{flex:1;background:#fff;color:var(--action);border:0;padding:8px 10px;font:700 15px \"Source Sans 3\",system-ui,sans-serif;cursor:pointer}\n"
  ".seg button.on{background:var(--action);color:#fff}\n"
  ".tag{display:inline-block;font:700 13px \"Source Sans 3\",system-ui,sans-serif;text-transform:uppercase;letter-spacing:.05em;padding:3px 9px;border-radius:2px;margin-top:14px}\n"
  ".tag-pending{background:var(--gold);color:var(--ink)}\n"
  ".tag-done{background:var(--green);color:#fff}\n"
  ".tag-busy{background:var(--action);color:#fff}\n"
  ".tag-off{background:#71767a;color:#fff}\n"
  ".lower .wrap{display:grid;grid-template-columns:1fr 1fr;padding:0}\n"
  "@media(max-width:820px){.lower .wrap{grid-template-columns:1fr}}\n"
  ".panel{padding:40px 28px}\n"
  ".panel h2{font-size:32px}\n"
  ".panel-sky{background:var(--sky)}\n"
  "dl.facts{display:grid;grid-template-columns:auto 1fr;gap:10px 28px;margin:20px 0 0}\n"
  "dl.facts dt{font-weight:700}\n"
  "dl.facts dd{margin:0}\n"
  ".notice{border-left:8px solid var(--gold);background:#faf3d1;padding:14px 16px;margin-top:24px}\n"
  ".links{margin-top:18px}\n"
  ".links a{display:block;padding:7px 0;font-size:18px}\n"
  ".links a::before{content:\"\\2192\\00a0\";font-weight:700;text-decoration:none;display:inline-block}\n"
  "footer{background:var(--navy);color:#fff;font-size:15px}\n"
  "footer .wrap{display:flex;justify-content:space-between;gap:10px 20px;flex-wrap:wrap;padding-top:24px;padding-bottom:24px}\n"
  "</style></head><body>\n"
  "\n"
  "<div class=\"banner\">\n"
  "  <div class=\"wrap row\">\n"
  "    <svg width=\"16\" height=\"16\" viewBox=\"0 0 60 60\" aria-hidden=\"true\"><circle cx=\"30\" cy=\"30\" r=\"29\" fill=\"#ffbe2e\"/><circle cx=\"30\" cy=\"30\" r=\"24\" fill=\"#162e51\"/></svg>\n"
  "    <span>An official-looking website of the Stereotype Machine</span>\n"
  "    <button id=\"howBtn\" aria-expanded=\"false\" aria-controls=\"howMore\">Here's how you know &#9662;</button>\n"
  "  </div>\n"
  "  <div class=\"wrap more\" id=\"howMore\" hidden>You don't. It only <em>looks</em> official, and that is exactly why its labels feel true.</div>\n"
  "</div>\n"
  "\n"
  "<header class=\"site\">\n"
  "  <div class=\"wrap head\">\n"
  "    <a class=\"brand\" href=\"/\">\n"
  "      <span class=\"mark\">SM</span>\n"
  "      <svg width=\"58\" height=\"58\" viewBox=\"0 0 60 60\" aria-hidden=\"true\"><circle cx=\"30\" cy=\"30\" r=\"29\" fill=\"#ffbe2e\"/><circle cx=\"30\" cy=\"30\" r=\"25\" fill=\"#162e51\" stroke=\"#fff\" stroke-width=\"1.5\"/><circle cx=\"30\" cy=\"30\" r=\"18\" fill=\"none\" stroke=\"#ffbe2e\" stroke-width=\"1.2\" stroke-dasharray=\"2 2\"/><path d=\"M30 17l3.5 8.2 8.9.8-6.7 5.9 2 8.7L30 36l-7.7 4.6 2-8.7-6.7-5.9 8.9-.8z\" fill=\"#ffbe2e\"/></svg>\n"
  "      <span class=\"brand-text\">Stereotype Machine<br>Bureau of Classification</span>\n"
  "    </a>\n"
  "    <button class=\"appeal\" id=\"appealBtn\" aria-controls=\"appealNote\" aria-expanded=\"false\">Disagree with your label\? &rsaquo;</button>\n"
  "  </div>\n"
  "  <nav class=\"main\" aria-label=\"Main\"><div class=\"wrap\">\n"
  "    <a href=\"#record\">Your record</a><a href=\"#details\">Case details</a><a href=\"/photo.jpg\" download=\"scan.jpg\">Download photo</a>\n"
  "  </div></nav>\n"
  "</header>\n"
  "<div class=\"appeal-note\" id=\"appealNote\" hidden><div class=\"wrap\">Appeals are reviewed by the same machine that made the decision.</div></div>\n"
  "\n"
  "<main>\n"
  "  <section class=\"hero\"><div class=\"wrap\">\n"
  "    <div>\n"
  "      <div class=\"eyebrow\">Welcome to your classification</div>\n"
  "      <h1>Your scan has been received and filed</h1>\n"
  "      <p>Arrange your objects on the grid and press the button on the device. Every scan is recorded, numbered, and prepared for classification.</p>\n"
  "      <div class=\"actions\">\n"
  "        <button class=\"btn btn-primary\" id=\"scanBtn\">Scan from here</button>\n"
  "        <button class=\"btn btn-outline\" id=\"turnBtn\">Turn photo &#8635;</button>\n"
  "        <button class=\"btn btn-outline\" id=\"screenBtn\">Turn screen &#8635;</button>\n"
  "      </div>\n"
  "    </div>\n"
  "    <div class=\"card\" id=\"record\">\n"
  "      <div class=\"seg\" role=\"tablist\" aria-label=\"Camera view\">\n"
  "        <button id=\"tabLive\" class=\"on\" role=\"tab\" aria-selected=\"true\">Live view</button>\n"
  "        <button id=\"tabRec\" role=\"tab\" aria-selected=\"false\">Latest record</button>\n"
  "      </div>\n"
  "      <h2 id=\"cardTitle\">Live view</h2>\n"
  "      <div class=\"recline\" id=\"recLine\">Live from the device</div>\n"
  "      <div class=\"photo\">\n"
  "        <span id=\"empty\" style=\"display:none\">Press the button on the device<br>to create your first record.</span>\n"
  "        <img id=\"live\" alt=\"Live camera view\" style=\"display:block\">\n"
  "        <img id=\"photo\" alt=\"Latest scan\">\n"
  "      </div>\n"
  "      <span class=\"tag tag-pending\" id=\"statusTag\">Awaiting scan</span>\n"
  "    </div>\n"
  "  </div></section>\n"
  "\n"
  "  <section class=\"lower\"><div class=\"wrap\">\n"
  "    <div class=\"panel\" id=\"details\">\n"
  "      <h2>Case details</h2>\n"
  "      <dl class=\"facts\">\n"
  "        <dt>Record number</dt><dd id=\"fNum\">&mdash;</dd>\n"
  "        <dt>Photo orientation</dt><dd id=\"fRot\">&mdash;</dd>\n"
  "        <dt>Classification</dt><dd>Pending review</dd>\n"
  "        <dt>Device</dt><dd>ESP32-S3 scanner</dd>\n"
  "      </dl>\n"
  "      <div class=\"notice\"><strong>Classification is not available yet.</strong> Your label and its explanation will appear here once the classifier is connected.</div>\n"
  "    </div>\n"
  "    <div class=\"panel panel-sky\">\n"
  "      <h2>Other tools</h2>\n"
  "      <div class=\"links\">\n"
  "        <a href=\"/photo.jpg\" target=\"_blank\">View the latest photo</a>\n"
  "        <a href=\"/photo.jpg\" download=\"scan.jpg\">Download the latest photo</a>\n"
  "        <a href=\"/status\" target=\"_blank\">Device status (raw data)</a>\n"
  "      </div>\n"
  "    </div>\n"
  "  </div></section>\n"
  "</main>\n"
  "\n"
  "<footer><div class=\"wrap\"><span>Stereotype Machine &middot; Design for Physical Interaction</span><span>A class project. Not a government website.</span></div></footer>\n"
  "\n"
  "<script>\n"
  "const $ = id => document.getElementById(id);\n"
  "let shown = -1, first = true, mode = 'live', liveRunning = false, backTimer = null;\n"
  "let recordText = 'No record on file';\n"
  "function tag(text, cls) { const t = $('statusTag'); t.textContent = text; t.className = 'tag ' + cls; }\n"
  "function setBusy(b) { $('scanBtn').disabled = b; $('turnBtn').disabled = b; $('screenBtn').disabled = b; }\n"
  "\n"
  "// Live view: ask the board for a fresh picture, show it, then ask again\n"
  "function nextLive() {\n"
  "  if (mode !== 'live') { liveRunning = false; return; }\n"
  "  const n = new Image();\n"
  "  n.onload = () => { $('live').src = n.src; setTimeout(nextLive, 250); };\n"
  "  n.onerror = () => setTimeout(nextLive, 1000);\n"
  "  n.src = '/live.jpg\?t=' + Date.now();\n"
  "}\n"
  "function showMode(m) {\n"
  "  mode = m;\n"
  "  const live = m === 'live';\n"
  "  $('tabLive').classList.toggle('on', live); $('tabLive').setAttribute('aria-selected', live);\n"
  "  $('tabRec').classList.toggle('on', !live); $('tabRec').setAttribute('aria-selected', !live);\n"
  "  $('cardTitle').textContent = live \? 'Live view' : 'Latest record';\n"
  "  $('recLine').textContent = live \? 'Live from the device' : recordText;\n"
  "  $('live').style.display = live \? 'block' : 'none';\n"
  "  $('photo').style.display = (!live && shown > 0) \? 'block' : 'none';\n"
  "  $('empty').style.display = (!live && shown <= 0) \? 'block' : 'none';\n"
  "  if (live && !liveRunning) { liveRunning = true; nextLive(); }\n"
  "}\n"
  "\n"
  "async function check() {\n"
  "  try {\n"
  "    const s = await (await fetch('/status', {cache: 'no-store'})).json();\n"
  "    $('fRot').textContent = s.rotate + '\302\260';\n"
  "    if (s.scans > 0 && s.scans !== shown) {\n"
  "      const isNew = !first;\n"
  "      const next = new Image();\n"
  "      next.onload = () => {\n"
  "        $('photo').src = next.src;\n"
  "        const num = 'SM-' + String(s.scans).padStart(4, '0');\n"
  "        recordText = 'Record ' + num + ' \302\267 filed ' + new Date().toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});\n"
  "        $('fNum').textContent = num;\n"
  "        tag('Received', 'tag-done');\n"
  "        shown = s.scans;\n"
  "        if (isNew) {                       // a new scan just happened: show it for 6 seconds\n"
  "          showMode('rec');\n"
  "          clearTimeout(backTimer);\n"
  "          backTimer = setTimeout(() => showMode('live'), 6000);\n"
  "        } else {\n"
  "          showMode(mode);\n"
  "        }\n"
  "      };\n"
  "      next.src = '/photo.jpg\?n=' + s.scans;\n"
  "    } else if (shown > 0) {\n"
  "      tag('Received', 'tag-done');\n"
  "    }\n"
  "    first = false;\n"
  "  } catch (e) {\n"
  "    tag('Device offline', 'tag-off');\n"
  "  }\n"
  "}\n"
  "$('tabLive').onclick = () => { clearTimeout(backTimer); showMode('live'); };\n"
  "$('tabRec').onclick = () => { clearTimeout(backTimer); showMode('rec'); };\n"
  "showMode('live');\n"
  "async function act(path) {\n"
  "  setBusy(true); tag('Processing', 'tag-busy');\n"
  "  try { await fetch(path, {cache: 'no-store'}); } catch (e) {}\n"
  "  setBusy(false); check();\n"
  "}\n"
  "$('scanBtn').onclick = () => act('/scan');\n"
  "$('turnBtn').onclick = () => act('/rotate');\n"
  "$('screenBtn').onclick = () => act('/screen');\n"
  "$('howBtn').onclick = () => { const m = $('howMore'); m.hidden = !m.hidden; $('howBtn').setAttribute('aria-expanded', !m.hidden); };\n"
  "$('appealBtn').onclick = () => { const n = $('appealNote'); n.hidden = !n.hidden; $('appealBtn').setAttribute('aria-expanded', !n.hidden); };\n"
  "check();\n"
  "setInterval(check, 1000);\n"
  "</script>\n"
  "</body></html>\n"
  "\n";

void pageHome() { server.send(200, "text/html", HOME_PAGE); }

void pageRotate() {
  rotateDegrees = (rotateDegrees + 90) % 360;
  prefs.putInt("turn", rotateDegrees);
  Serial.printf("Photo turn is now %d degrees\n", rotateDegrees);
  if (screenOK) gfx->fillScreen(0x0000);
  takeScan();
  server.sendHeader("Location", "/");
  server.send(303, "text/plain", "");
}

// Turns only the screen by 90 degrees (for a screen mounted on its side). The web photo stays the same.
void pageScreenTurn() {
  screenTurn = (screenTurn + 1) % 4;
  prefs.putInt("screen", screenTurn);
  Serial.printf("Screen turn is now %d degrees\n", screenTurn * 90);
  if (screenOK) {
    gfx->setRotation(screenTurn);
    gfx->fillScreen(0x0000);
    frozenUntil = 0;                           // go straight back to the live view
  }
  server.sendHeader("Location", "/");
  server.send(303, "text/plain", "");
}

void pagePhoto() {
  if (!lastPhoto) { server.send(404, "text/plain", "No scan yet"); return; }
  server.sendHeader("Cache-Control", "no-store");
  server.setContentLength(lastPhotoLen);
  server.send(200, "image/jpeg", "");
  server.sendContent((const char*)lastPhoto, lastPhotoLen);
}

// Live picture for the web page: a fresh photo each time it is asked for (not saved, no beep)
void pageLive() {
  if (!cameraOK || busy) { server.send(503, "text/plain", "busy"); return; }
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) { server.send(503, "text/plain", "no picture"); return; }
  uint8_t* jpg = nullptr;
  size_t len = 0;
  bool ok = false;
  if (fb->format == PIXFORMAT_JPEG) {
    jpg = (uint8_t*)bigAlloc(fb->len);
    if (jpg) { memcpy(jpg, fb->buf, fb->len); len = fb->len; ok = true; }
  } else if (rotateDegrees == 90 || rotateDegrees == 180 || rotateDegrees == 270) {
    ok = rotatedJpeg(fb, rotateDegrees, &jpg, &len);
  } else {
    ok = frame2jpg(fb, 70, &jpg, &len);
  }
  esp_camera_fb_return(fb);
  if (!ok || !jpg) { server.send(500, "text/plain", "could not make picture"); return; }
  server.sendHeader("Cache-Control", "no-store");
  server.setContentLength(len);
  server.send(200, "image/jpeg", "");
  server.sendContent((const char*)jpg, len);
  free(jpg);
}

void pageScan() {
  takeScan();
  server.sendHeader("Location", "/");
  server.send(303, "text/plain", "");
}

void pageStatus() {
  String json = "{\"scans\":" + String(scanCount) + ",\"busy\":" + (busy ? "true" : "false") +
                ",\"rotate\":" + String(rotateDegrees) + "}";
  server.send(200, "application/json", json);
}

// ---------------- setup + loop ----------------
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== STEREOTYPE MACHINE - Step 11 ===");
  prefs.begin("stereo", false);
  // "turn" is a new name on purpose: the old Step 10 sketch saved its own turn (270) as "rot",
  // and that leftover was turning this screen's picture sideways.
  rotateDegrees = prefs.getInt("turn", rotateDegrees);
  screenTurn = prefs.getInt("screen", screenTurn);
  Serial.printf("Photo turn: %d degrees   Screen turn: %d degrees\n", rotateDegrees, screenTurn * 90);

  pinMode(BUTTON_PIN, INPUT_PULLUP);
  if (USE_BUZZER) { pinMode(BUZZER_PIN, OUTPUT); digitalWrite(BUZZER_PIN, BUZZER_OFF); }

  // screen first, so it can show what is happening
  pinMode(TFT_BL, OUTPUT);
  digitalWrite(TFT_BL, HIGH);
  screenOK = gfx->begin();
  if (screenOK) {
    gfx->setRotation(screenTurn);
    screenBuf = (uint16_t*)bigAlloc((size_t)SCREEN_W * SCREEN_H * 2);
    screenText("STEREOTYPE", "MACHINE");
    Serial.println("Screen OK");
  } else {
    Serial.println("SCREEN FAILED - check the 8 screen wires.");
  }

  cameraOK = startCamera();
  if (!cameraOK) {
    Serial.println("CAMERA FAILED. Unplug USB, check the camera ribbon. Check Tools > PSRAM.");
    screenText("Camera failed", "Check ribbon");
    while (true) delay(1000);
  }
  Serial.println("Camera OK");

  // Wi-Fi is optional: try for 15 seconds, then carry on without it
  screenText("Joining Wi-Fi", WIFI_NAME);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_NAME, WIFI_PASSWORD);
  Serial.print("Joining WiFi");
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(500);
    Serial.print(".");
  }
  wifiOK = (WiFi.status() == WL_CONNECTED);
  if (wifiOK) {
    server.on("/", pageHome);
    server.on("/photo.jpg", pagePhoto);
    server.on("/scan", pageScan);
    server.on("/status", pageStatus);
    server.on("/rotate", pageRotate);
    server.on("/screen", pageScreenTurn);
    server.on("/live.jpg", pageLive);
    server.begin();
    String ip = WiFi.localIP().toString();
    Serial.println("\nWiFi OK. Web page: http://" + ip);
    screenText("Wi-Fi OK", ip.c_str());
  } else {
    WiFi.disconnect();
    Serial.println("\nNo Wi-Fi - working with the screen only (that's OK).");
    screenText("No Wi-Fi", "Screen only");
  }
  delay(1500);

  Serial.println("READY! Press the button to scan.");
  beep(150);
}

int lastRaw = HIGH, stable = HIGH;
unsigned long changedAt = 0;

void loop() {
  if (wifiOK) server.handleClient();

  int raw = digitalRead(BUTTON_PIN);           // button with 20 ms debounce
  if (raw != lastRaw) { changedAt = millis(); lastRaw = raw; }
  if (millis() - changedAt >= 20 && raw != stable) {
    stable = raw;
    if (stable == LOW) takeScan();             // one press = one scan
  }

  // live viewfinder (about 8 pictures a second) when no scan photo is being shown
  if (screenOK && cameraOK && !busy && (long)(millis() - frozenUntil) > 0 && millis() - lastPreview > 120) {
    lastPreview = millis();
    camera_fb_t* fb = esp_camera_fb_get();
    if (fb) { showFrame(fb); esp_camera_fb_return(fb); }
  }
  delay(1);
}
