"""The micro sensor board's geometry, in one place: the KiCad build (build_board.py) places the parts from it and
the case script (../cad/scripts/board_case.py) cuts its holes and posts from it.

Board coordinates in mm, as in KiCad: origin at the board's top-left corner, x to the right, y DOWN.
"Top" edge = y 0, where the ESP's USB-C sticks out.
"""

W, H = 66.0, 40.0                 # board outline
CORNER_R = 1.5
HOLES = [(3.0, 3.0), (63.0, 3.0), (3.0, 37.0), (63.0, 37.0)]   # M3, 3.2 mm; the case's screws go through them
HOLE_D = 3.2
BOSS_R = 3.5                      # the case's posts around each hole (keep parts out of this radius)

P = 2.54

# ESP32-C3 SuperMini, soldered on its own header (2.5 mm plastic): USB-C end at the top edge.
ESP_X, ESP_Y = 22.0, -1.2         # module's top-left corner (it overhangs the top edge by 1.2 mm)
ESP_W, ESP_L = 18.0, 22.5
ESP_COL_A = ESP_X + (ESP_W - 15.24) / 2          # 5V G 3V3 4 3 2 1 0 (from the USB end)
ESP_COL_B = ESP_COL_A + 15.24                    # 5 6 7 8 9 10 20 21
ESP_ROW0 = ESP_Y + 3.3                           # first pin row
ESP_PINS_A = ['5V', 'GND', '3V3', 'IO4', 'IO3', 'IO2', 'IO1', 'IO0']
ESP_PINS_B = ['IO5', 'IO6', 'IO7', 'IO8', 'IO9', 'IO10', 'IO20', 'IO21']
USB_FACE_Y = ESP_Y - 1.3          # the USB-C socket's face (y < 0: past the board edge)
USB_X = ESP_X + ESP_W / 2         # socket centre
ESP_TOP_Z = 2.5 + 1.0             # module board top above the PCB top (header 2.5 + 1.0 board)
USB_Z = ESP_TOP_Z + 1.6           # socket centre above the PCB top (socket 3.2 tall)
ANTENNA_KEEPOUT = (25.5, 15.0, 36.5, 21.6)     # no copper under the ESP's chip antenna (x0, y0, x1, y1)

# HLK-LD2410C, antenna up, on its 5-pin header: pins along its left long edge.
RADAR_X, RADAR_Y = 43.0, 2.5      # module's top-left corner; 16 x 22
RADAR_W, RADAR_L = 16.0, 22.0
RADAR_PIN_X = RADAR_X + 1.6
RADAR_PIN_Y0 = RADAR_Y + 5.9
RADAR_PINS = ['VCC', 'GND', 'OUT', 'RX', 'TX']

# SCD40 module (TENSTAR, 13.4 x 10.5) on its 4-pin header along the top 13.4 mm edge
SCD_X, SCD_Y = 45.0, 27.5
SCD_W, SCD_L = 13.4, 10.5
SCD_PIN_X0 = SCD_X + 2.9
SCD_PIN_Y = SCD_Y + 1.4
SCD_PINS = ['GND', 'VCC', 'SCL', 'SDA']
SCD_TOP_Z = 2.5 + 1.0 + 6.5       # sensor top above the PCB top

# Power, left side
J1_PIN1 = (5.0, 15.0)             # 12 V screw terminal, pin 2 (GND) 5.08 below; wires enter from the left edge
J1_BODY = (0.28, 11.9, 10.2, 23.2)
J1_TOP_Z = 9.5
J1_WIRE_Z = 4.5                   # wire entry centre above the PCB top
U1_PIN1 = (10.2, 36.0)            # K7805-500R3 (R-78E footprint), pins 1 Vin, 2 GND, 3 Vout along +x
U1_TOP_Z = 10.2
CAP_TOP_Z = 11.0                  # C1/C2: 5 mm electrolytics, 22 uF 35 V are 5 x 11 mm

# LED: a 5 mm through-hole WS2812D-F5 (same chip as the WS2812B, GRB), soldered straight into the board.
# Legs 1 DOUT, 2 VDD (longest), 3 GND, 4 DIN, on the wide-pin footprint (2.16 mm apart: easy to solder)
LED_AREA = (29.4, 28.4, 42.4, 37.6)   # the free spot it stands in (kept clear of other parts)
LED = ((LED_AREA[0] + LED_AREA[2]) / 2, (LED_AREA[1] + LED_AREA[3]) / 2)
LED_PIN1 = (LED[0] - 3.24, LED[1])    # pads along +x, the LED's centre between pads 2 and 3
LED_TOP_Z = 9.6                   # 8.6 mm LED, its rim about 1 mm above the board

PCB_T = 1.6
TALLEST_Z = max(U1_TOP_Z, SCD_TOP_Z, J1_TOP_Z, CAP_TOP_Z)     # above the PCB top


def esp_pin(name):
    if name in ESP_PINS_A:
        return ESP_COL_A, ESP_ROW0 + ESP_PINS_A.index(name) * P
    return ESP_COL_B, ESP_ROW0 + ESP_PINS_B.index(name) * P
