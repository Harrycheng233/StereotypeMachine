# Stereotype Machine

**A speculative border-control installation that turns eight everyday choices into an institutional identity.**

Stereotype Machine combines physical interaction, speculative design, and design fiction. Visitors answer eight Yes/No questions on a computer. Their answers become a black-and-white optical pattern, which must be photographed by a physical scanner before a fictional authority will recognize them.

The scanner sends its photograph over local Wi-Fi. Computer vision decodes the image, a deterministic classification engine assigns a behavioral profile, and the interface issues an admission decision and a downloadable record.

The redundancy is deliberate: the computer already knows the answers, but the institution requires the machine to verify them. The work explores how standardized procedures and technical systems turn arbitrary preferences into apparent authority.

> All classifications and admission decisions are fictional. This project has no psychological, legal, or real immigration assessment validity.

## Experience

```text
START → Eye animation → Machine initialization → Eight questions
  → Static optical pattern → Physical photograph → Optical decoding
  → Machine verification sequence → Classification and decision
  → Admission record → Next applicant
```

- **Exhibition mode:** an English-only desktop interface with large typography, a modernist grid, black-and-white graphics, and restrained fluorescent-green and red accents.
- **Physical scanner:** an ESP32-S3 camera, button, buzzer, and 240 × 240 ST7789 display.
- **Optical verification:** rectangle detection, orientation checks, perspective correction, and eight-cell black/white decoding using OpenCV.
- **Classification:** eight questions, four dimensions, 16 deterministic labels, and a configurable admission threshold.
- **Motion:** a blinking-eye opening, duplicated typography, sliced text, and localized display-fault graphics. Reduced-motion preferences are supported.
- **Admission records:** self-contained SVG, high-resolution PNG, card-size PDF, and browser printing for both permitted and denied outcomes.
- **Operator console:** device controls, camera images, decoding quality, sampling regions, and classification traces.
- **Local-first operation:** no cloud database, external AI API, or internet connection is required during use.

The optical pattern and its container remain completely still while awaiting a scan. Failed or uncertain images request another photograph instead of generating a classification.

## Architecture

| Layer | Responsibility | Technology |
| --- | --- | --- |
| Firmware | Camera capture, button, display, buzzer, Wi-Fi, HTTP endpoints | Arduino C++ / ESP32-S3 |
| Device service | Polling, new-scan detection, JPEG retrieval, connection handling | Python / HTTPX |
| Vision | Optical pattern detection, correction, decoding, quality checks | OpenCV / Pillow |
| Classification | JSON validation, scoring, profiles, decisions | Python / JSON |
| Session | Scan baseline, result provenance, retries, participant reset | FastAPI / in-memory state |
| Exhibition and debug | Questionnaire, encoding, motion, results, record export | HTML / CSS / vanilla JavaScript / SVG |

**The formal classification input is the decoded photograph, not the questionnaire answers.** Device mode cannot call the mock scan interface. Diagnostic image uploads do not issue assessment records.

## Quick start — without hardware

Requirements: **Python 3.11+** and a modern desktop browser. Node.js is only needed to run frontend module tests; there is no frontend build step.

Clone the repository and open a terminal in its root directory.

### Windows PowerShell

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### macOS / Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
cp .env.example .env
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Create `.env` only once; keep an existing local configuration. Leave the server terminal running.

1. Open the exhibition at **http://127.0.0.1:8000/**.
2. Open **http://127.0.0.1:8000/debug** in another tab in the same browser.
3. Click **START**, answer all eight questions, and wait for the static pattern.
4. In Debug, click **Use current questionnaire answers**, then **MOCK / Simulate pattern scan**.
5. The mock device produces a synthetic low-resolution photograph, which passes through the same optical decoder and classification pipeline.
6. Return to the exhibition, view the result, and choose **Issue document**.

Mock mode is visibly marked as a preview. Exported mock records retain that marking.

## Running with the physical scanner

### Hardware and firmware

The current installation uses a **Freenove ESP32-S3 WROOM** with a camera, physical button, buzzer, and ST7789 TFT display. The existing camera image size is 320 × 240 pixels. Wiring and pin definitions are in `firmware/scanner/scanner.ino`; verify them against your own board before adapting the firmware.

For a new device:

1. Open `firmware/scanner/scanner.ino` in Arduino IDE.
2. Copy `wifi_config.example.h` to `wifi_config.h` in the same folder.
3. Set your local 2.4 GHz Wi-Fi name and password in `wifi_config.h`.
4. Use the validated configuration below, then compile and upload.

| Setting | Validated value |
| --- | --- |
| Board | ESP32S3 Dev Module |
| Espressif ESP32 package | 4.0.0 |
| GFX Library for Arduino | 1.7.0, Moon On Our Nation |
| Flash size | 8 MB |
| Partition scheme | 8M with spiffs |
| PSRAM | OPI PSRAM |
| Serial monitor | 115200 baud |

The Arduino firmware does not read the computer's `.env`. Wi-Fi credentials belong only in the ignored local header. A working scanner does not need to be reflashed each time it is used.

### Connect the backend

Put the computer and scanner on a network where they can communicate. A computer-hosted 2.4 GHz hotspot is suitable. Power the scanner using USB or a compatible power bank, then read its assigned IP address from the serial monitor/device display.

Edit your local `.env`:

```dotenv
STM_MODE=device
ESP32_URL=http://192.168.1.100
STM_TIMEOUT=8
STM_POLL_INTERVAL=1
```

Replace the example address with the scanner's actual address. Restart the backend after changing configuration.

After the eighth answer, point the scanner squarely at the screen. Include the entire black border and surrounding white margin, keep the device steady, and press the physical button. A new photograph is retrieved automatically. Old photographs captured before the session's waiting baseline are not reused as new scans.

### Starting another day

1. Enable the same local network/hotspot.
2. Power the scanner and wait for Wi-Fi connection.
3. Start the backend using the command above.
4. Open the exhibition and enter browser fullscreen mode.
5. If the scanner's IP has changed, update `ESP32_URL` and restart the backend.

Internet access is unnecessary, but the computer and scanner must be able to reach each other. Some institutional networks isolate connected devices; use an appropriate local hotspot when needed.

## Scoring and classification

Current rules version: **`be08-v2`**.

- Each answer matching the fictional institution's preferred answer earns **1 point**; all other answers earn 0.
- Eight questions produce a total score from **0 to 8**.
- **5–8 points: ENTRY PERMITTED.**
- **0–4 points: ENTRY DENIED.**

The preferred eight-bit sequence is `10101001` (Yes = 1, No = 0). Questions are grouped into four dimensions: **Compliance, Predictability, Discretion, and Transparency**. Each dimension scores 0–2. A dimension scoring 2 contributes a `1` to the four-bit profile code; otherwise it contributes `0`.

The profile selects one of 16 identity labels. The admission decision uses the **total score**, independently of the number of fully aligned dimensions. The same label can therefore receive different admission decisions for different answer combinations.

| File | Editable content |
| --- | --- |
| `data/questions.json` | Questions, preferred answers, institutional text |
| `data/rules.json` | Dimension definitions, question order, scoring, admission threshold |
| `data/labels.json` | Profile labels, descriptions, administrative remarks |
| `data/assessments.json` | Dimension assessments and decision text |

Keep the four database versions consistent. Configuration is validated at startup; restart the backend after edits. Full rules and examples are documented in [the classification specification](docs/classification.md).

## Optical pattern and calibration

`config/optical_pattern.json` is the shared source of geometry and quality thresholds for the frontend encoder and backend decoder. The pattern has eight horizontal cells, a thick rectangular border, an asymmetric orientation marker, and a white quiet zone.

Use `/debug` to inspect the original photograph, threshold image, corrected image, sampling regions, and per-cell darkness. It also supports diagnostic JPEG uploads, limited to 5 MB and 12 megapixels.

For more consistent captures, avoid screen reflections, excessive exposure, motion blur, clipped borders, and steep viewing angles. Keep the pattern large enough in the camera image. See [optical documentation](docs/optical.md) for calibration and known limits.

## Admission records

Records use an independent SVG template in `frontend/templates/admission-card.svg` and receive data from the current backend classification result.

| Format | Output |
| --- | --- |
| SVG | 85.6 × 54 mm; embedded local fonts |
| PNG | 2022 × 1276 pixels, corresponding to approximately 600 dpi at card size |
| PDF | One 85.6 × 54 mm page containing a high-resolution raster image |
| Print | Browser print layout using the same SVG |

Records include the classification, decision, administrative remark, eight-bit sequence, profile code, record ID, UTC issue time, and **FICTIONAL DOCUMENT** marking. The decorative optical graphic on a record is not the scanner's questionnaire pattern.

For printing, select actual size/100% and suitable paper. Physical printer behavior remains to be validated. Export and printing run locally in the browser.

## Repository layout

```text
firmware/scanner/    ESP32 Arduino sketch and example Wi-Fi configuration
backend/            API, device service, session, optical decoder, classifier
frontend/           Exhibition, operator console, local fonts, motion, SVG records
config/             Shared optical geometry and quality thresholds
data/               Editable questionnaire and classification databases
tests/              Python regression tests and JavaScript module tests
docs/               Architecture, development notes, calibration, roadmap
.github/workflows/  Automated Python and JavaScript checks
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
node --test tests/test_document.mjs tests/test_motion.mjs
```

Use `.venv/bin/python` on macOS/Linux. JavaScript tests require a recent Node.js version with ES module syntax detection; CI uses Node 24.

Current local validation: **64 Python tests and 10 JavaScript tests passing**. Coverage includes all 256 input combinations, all 2,048 single-answer flips, the 4/5-point admission boundary, synthetic optical captures, image rejection, device communication, session isolation, record generation, and motion cancellation/reduced motion.

Under the current five-point rule, 93 input combinations permit entry and 163 deny it. These are deterministic outcomes of the fictional rules, not statistical claims about people.

## Privacy and deployment boundaries

- Run on a trusted local computer; the default server binds only to `127.0.0.1`.
- There is no authentication layer for public or shared-network hosting.
- Backend session/diagnostic state and browser questionnaire state are kept in memory; the application does not maintain a participant history.
- Explicitly downloaded records are saved by the browser to the user's chosen local destination.
- `.env`, local Wi-Fi credentials, runtime outputs, and real scan samples are excluded from Git.
- Do not force-add participant photographs, answers, credentials, or exported records to the repository.

## Status and limitations

The questionnaire → physical scan → decoding → classification workflow has been demonstrated with the actual scanner. The exhibition interface, motion, and record exports have also been checked using an isolated mock device. Final exhibition acceptance should include repeat physical captures with the latest interface, power-bank operation, network reconnection, continuous participants, and any intended printer.

The eight-bit pattern has no checksum or session identifier, so it cannot detect every valid-looking bit error or prove that a photograph depicts the current questionnaire. The scanner stores only its latest photograph; rapid captures can overwrite intermediate images. Quality thresholds are rejection heuristics, not a measured accuracy guarantee. This is an exhibition prototype, not a production identification system.

Further documentation is currently maintained in Chinese: [architecture](docs/architecture.md), [development](docs/development.md), [frontend design](docs/frontend-design.md), and [roadmap](docs/roadmap.md).

## Fonts and third-party notices

IBM Plex Sans and IBM Plex Mono are bundled for offline use under their included license. Source information and the license are in [`frontend/assets/fonts/`](frontend/assets/fonts/). Dependency licenses remain with their respective projects.
