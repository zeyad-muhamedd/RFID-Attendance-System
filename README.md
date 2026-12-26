# RFID Attendance System

Student check-in / check-out system using Arduino Uno, RC522 and live Excel logging.

![Wiring diagram](Hardware/RFID_Full_Wiring_Diagram.png)

## Features
- First tap checks in, second tap (after 10 seconds) checks out
- Unknown cards are rejected
- LCD shows totals and the names still inside
- Attendance is saved to Excel after each scan
- Previous sessions are archived automatically

## Hardware
| Component | Pin |
|---|---|
| RC522 SS / RST | D10 / D9 |
| RC522 MOSI / MISO / SCK | D11 / D12 / D13 |
| Green LED | D7 |
| Red LED | D4 |
| Buzzer | D6 |
| I2C LCD 16x2 (0x27) SDA / SCL | A4 / A5 |

The RC522 is powered from 3.3V, not 5V.

## Requirements
- Windows with desktop Microsoft Excel
- Python 3
- Arduino libraries: `MFRC522`, `LiquidCrystal I2C`

## Setup
1. Upload `Arduino/RFID_Student_Attendance/RFID_Student_Attendance.ino` to the Arduino Uno.
2. Install dependencies: `pip install -r requirements.txt`
3. Close the Serial Monitor, then run `Scripts/START_ATTENDANCE.bat`.
   The default port is COM3. Edit `PORT` in the file if needed.
4. Optional: run `Scripts/CREATE_DESKTOP_ICON.bat` to create a desktop shortcut.

## Usage
- Wait for `LIVE ATTENDANCE` before scanning.
- Keep Excel open and do not edit it during a session.
- One visit per student per session.
- Press `Ctrl+C` to end the session. Do not restart between check-in and check-out.

## Registering new cards
Edit `NAMES` in `Python/attendance.py` (exactly five), then run:

```
python Python/attendance.py --enroll --replace --port COM3
```