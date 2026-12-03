// I/O board rev 0.5 – 3D-printed case
// ------------------------------------------------------------------
// Four printed parts: tray (bottom), lid, front plate, push-rod for SW3.
// Bought parts: 2 × 3 mm acrylic rod (light pipes), a short USB-C
// panel-mount extension (J2 sits 24 mm behind the plate), screws.
//
// All positions come from hardware/io-board/io-board.kicad_pcb (rev 0.5):
// board 120 × 140 mm, outline (100,100)–(220,240), mounting holes
// H1–H4 at 4 mm from the corners, connector courtyards.
// Case coordinates: X = board x − 100 (left edge 0 … right edge 120),
// Y = 240 − board y (front edge 0 … back edge 140), Z up, 0 = under the tray.
//
// Render one part:   openscad -D 'part="tray"' -o tray.stl io-board-case.scad
// parts: "assembly", "open", "board" (previews), "tray", "lid", "plate", "pushrod"
// ------------------------------------------------------------------

part = "assembly";

/* [Main sizes] */
wall      = 2.5;   // side, back and lid walls
floor_t   = 2.5;   // tray floor
gap       = 0.5;   // board edge to inner wall
standoff  = 5;     // under the board (THT pins stick out ~2.5 mm)
pcb_t     = 1.6;
height    = 55;    // outside height (LT 100 opening ≈ 60 mm)
plug_room = 24;    // board front edge → back face of the front plate:
                   // room for the mated ST1–ST3 plugs and their cable bend
plate_t   = 3;     // front plate
flange    = 12;    // front plate overlap past the case sides (opening ≈ 135 × 60)
flange_tb = 10;    // … above and below
split_above_pcb = 22;  // tray walls end this far above the board top (side windows end there)

/* [Cable exits from the plug chamber] */
cable_exit_floor = true;
cable_exit_left  = true;
cable_exit_right = false;

/* [Bought parts] */
usbc_cut   = [12.6, 6.8];  // panel-mount USB-C female, opening (w × h)
usbc_pitch = 28;           // its two screw holes, centre to centre (0 = none). MEASURE YOUR PART
usbc_hole  = 3.2;
pipe_d     = 3;            // acrylic light-pipe rod
sw_z       = 1.8;          // SW3 plunger centre above the board top (Alps SKHHLQA010)
panel_hole = 4.2;          // flange screws into the van panel

$fn = 48;
e = 0.01;

// ---------------- derived -----------------------------------------
pcb_bot = floor_t + standoff;
pcb_top = pcb_bot + pcb_t;
z_split = pcb_top + split_above_pcb;
x0 = -gap - wall;           x1 = 120 + gap + wall;      // outside X
yb = 140 + gap + wall;                                  // outside back
yf = -plug_room;                                        // back face of plate
inner_x0 = -gap; inner_x1 = 120 + gap;

holes = [[4,4],[116,4],[4,136],[116,136]];      // H1–H4 in case coords

function cx(x) = x - 100;
function cy(y) = 240 - y;

// side / back windows: [y_from, y_to, z_top_above_pcb] (board courtyards, +0.5 mm)
left_win  = [ [cy(158.56), cy(145.56)],   // J11 OUT1  WAGO 2601-1103
              [cy(182.56), cy(169.56)],   // J12 OUT2  WAGO 2601-1103
              [cy(211.70), cy(188.30)] ]; // J5  power WAGO 2604-1104
right_win = [ [cy(145.13), cy(128.63)],   // J10 inputs WAGO 2601-1104
              [cy(161.20), cy(147.80)],   // J8 Truma RJ12
              [cy(178.20), cy(164.80)] ]; // J9 Truma RJ12

// front plate features (case X, Z)
usb_pos  = [cx(113.8), 36];                 // panel USB-C (J2 is at X 13.8)
sw_pos   = [cx(187.4), pcb_top + sw_z];     // SW3 push-rod
led_z    = pcb_top + 3.2;                   // light-pipe axis (rod 1.7 mm above the board, clears the 1.5 mm SK6812MINI)
leds     = [[cx(203.82), cy(238.9)],        // D9 green "12 V on"   [X, Y of LED]
            [cx(209.6),  cy(237.3)]];       // D5 RGB status
vent_x   = [cx(196), cx(213)];              // in front of the SHT40 (x 210)
vent_z   = [20, 42];
boss_x   = [inner_x0 + 3.5, inner_x1 - 3.5];
boss_z   = [floor_t + 4.5, height - wall - 4];   // tray bosses / lid bosses

// ---------------- helpers -----------------------------------------
module box(a, b) { translate(a) cube([b[0]-a[0], b[1]-a[1], b[2]-a[2]]); }
module ycyl(x, z, y0, y1, d) { translate([x, y0, z]) rotate([-90,0,0]) cylinder(d=d, h=y1-y0); }
module rbox2(w, h, r) { offset(r) square([w-2*r, h-2*r], center=true); }

// ---------------- tray --------------------------------------------
module tray() {
  difference() {
    union() {
      box([x0, yf, 0], [x1, yb, floor_t]);                         // floor
      box([x0, yf, 0], [inner_x0, yb, z_split]);                   // left wall
      box([inner_x1, yf, 0], [x1, yb, z_split]);                   // right wall
      box([x0, yb - wall, 0], [x1, yb, z_split]);                  // back wall
      for (h = holes) translate([h[0], h[1], 0]) cylinder(d=7, h=pcb_bot);   // standoffs
      for (x = boss_x) box([x-3.5, yf, 0], [x+3.5, yf+8, boss_z[0]+3.5]);   // plate bosses
      // SW3 push-rod guide: tube ID 6.5 (collar) ending in a 3.8 mm ring
      hull() {
        ycyl(sw_pos[0], sw_pos[1], yf, -1.5, 10);
        box([sw_pos[0]-3, yf, 0], [sw_pos[0]+3, -1.5, 1]);
      }
      // light-pipe guides
      hull() {
        for (l = leds) ycyl(l[0], led_z, yf, -1.5, pipe_d + 3);
        box([leds[0][0]-3, yf, 0], [leds[1][0]+3, -1.5, 1]);
      }
    }
    // board pocket must stay clear above the standoffs
    for (h = holes) translate([h[0], h[1], 1]) cylinder(d=2.6, h=50);          // M3 self-tap pilot
    for (x = boss_x) ycyl(x, boss_z[0], yf-1, yf+8.5, 2.6);
    ycyl(sw_pos[0], sw_pos[1], yf-1, -4, 6.5);                                   // collar bore
    ycyl(sw_pos[0], sw_pos[1], -5, 0, 3.8);                                      // tip guide
    for (l = leds) ycyl(l[0], led_z, yf-1, 0, pipe_d + 0.3);
    // side windows, open to the top of the tray wall (the lid closes them)
    for (w = left_win)  box([x0-1, w[0]-0.5, pcb_bot+0.5], [inner_x0+e, w[1]+0.5, z_split+1]);
    for (w = right_win) box([inner_x1-e, w[0]-0.5, pcb_bot+0.5], [x1+1, w[1]+0.5, z_split+1]);
    // J1 programming USB-C at the back (x 120 → X 20), room for the plug overmould
    translate([cx(120), yb+1, pcb_top+1.6]) rotate([90,0,0]) linear_extrude(wall+3) rbox2(13, 8, 2);
    // cable exits of the plug chamber (ST1–ST3 at X 20 … 79)
    if (cable_exit_floor) box([cx(118), yf+3, -1], [cx(181), -2, floor_t+1]);
    if (cable_exit_left)  box([x0-1, yf+3, floor_t], [inner_x0+e, -3, z_split+1]);
    if (cable_exit_right) box([inner_x1-e, yf+3, floor_t], [x1+1, -3, z_split+1]);
  }
}

// ---------------- lid ---------------------------------------------
module lid() {
  difference() {
    union() {
      box([x0, yf, height-wall], [x1, yb, height]);
      box([x0, yf, z_split], [inner_x0, yb, height]);
      box([inner_x1, yf, z_split], [x1, yb, height]);
      box([x0, yb-wall, z_split], [x1, yb, height]);
      for (h = holes) translate([h[0], h[1], pcb_top+0.2]) {
        cylinder(d=7, h=height - pcb_top - 0.2);
        translate([0,0,12]) cylinder(d=10, h=height - pcb_top - 12.2);
      }
      for (x = boss_x) box([x-3.5, yf, boss_z[1]-3.5], [x+3.5, yf+8, height]);
    }
    for (h = holes) translate([h[0], h[1], 0]) {
      cylinder(d=3.4, h=height+1);
      translate([0,0, 2.5 + 40]) cylinder(d=6.5, h=height);   // head of an M3×40 sits at Z 42.5
    }
    for (x = boss_x) ycyl(x, boss_z[1], yf-1, yf+8.5, 2.6);
    // RESET / BOOT (SW1 x192, SW2 x203, y107): 3 mm holes for a pin
    for (x = [192, 203]) translate([cx(x), cy(107), height-wall-1]) cylinder(d=3, h=wall+2);
    // vent slots over the USB charger (U80 / L80, x 180–200, y 211–224)
    for (i = [0:5]) translate([cx(179) + i*4, cy(226), height-wall-1]) cube([1.8, 16, wall+2]);
  }
}

// ---------------- front plate -------------------------------------
module plate() {
  pz0 = -flange_tb; pz1 = height + flange_tb;
  difference() {
    union() {
      translate([x0-flange, yf-plate_t, pz0])
        cube([x1-x0+2*flange, plate_t, pz1-pz0]);
    }
    // case bosses: M3 countersunk
    for (x = boss_x, z = boss_z) {
      ycyl(x, z, yf-plate_t-1, yf+1, 3.4);
      translate([x, yf-plate_t-e, z]) rotate([-90,0,0]) cylinder(d1=6.4, d2=3.4, h=1.6);
    }
    // panel screws in the flange corners
    for (x = [x0-flange/2, x1+flange/2], z = [pz0+flange_tb/2, pz1-flange_tb/2]) {
      ycyl(x, z, yf-plate_t-1, yf+1, panel_hole);
      translate([x, yf-plate_t-e, z]) rotate([-90,0,0]) cylinder(d1=panel_hole*2, d2=panel_hole, h=panel_hole/2);
    }
    // USB-C panel socket
    translate([usb_pos[0], yf+1, usb_pos[1]]) rotate([90,0,0])
      linear_extrude(plate_t+2) rbox2(usbc_cut[0], usbc_cut[1], 1.5);
    if (usbc_pitch > 0) for (s = [-1,1]) ycyl(usb_pos[0] + s*usbc_pitch/2, usb_pos[1], yf-plate_t-1, yf+1, usbc_hole);
    // SW3 push-rod and light pipes
    ycyl(sw_pos[0], sw_pos[1], yf-plate_t-1, yf+1, 4.4);
    for (l = leds) ycyl(l[0], led_z, yf-plate_t-1, yf+1, pipe_d + 0.2);
    // vent slots in front of the SHT40
    for (x = [vent_x[0] : 3.2 : vent_x[1]-1.8])
      box([x, yf-plate_t-1, vent_z[0]], [x+1.8, yf+1, vent_z[1]]);
    // engraved labels (0.6 mm)
    translate([0, yf-plate_t+0.6, 0]) rotate([90,0,0]) linear_extrude(1) {
      translate([sw_pos[0], sw_pos[1]+6]) text("12 V", size=3.5, halign="center", font="Liberation Sans:style=Bold");
      translate([leds[0][0]-1, led_z+4]) text("on", size=2.8, halign="right", font="Liberation Sans");
      translate([leds[1][0]+1, led_z+4]) text("status", size=2.8, halign="left", font="Liberation Sans");
      translate([usb_pos[0], usb_pos[1]-10]) text("USB-C", size=3.2, halign="center", font="Liberation Sans:style=Bold");
    }
  }
}

// ---------------- SW3 push-rod (print lying) -----------------------
// nub d4 through the plate (2 mm proud) · collar d6 stops on the plate's
// back face · shaft d3.4 through the 3.8 ring · tip 0.3 mm before SW3.
module pushrod() {
  L_nub = plate_t + 2; L_col = 2; L_tot = plug_room + plate_t + 2 - 0.3;
  {
    cylinder(d=3.9, h=L_nub);
    translate([0,0,L_nub]) cylinder(d=6, h=L_col);
    translate([0,0,L_nub+L_col]) cylinder(d=3.4, h=L_tot-L_nub-L_col);
  }
}

// ---------------- board dummy for the preview ---------------------
module board_dummy() {
  // every plug, button and LED of rev 0.5 at its KiCad position (courtyard);
  // heights above the board from the datasheets (WAGO 2604 16.7, 2601 12.75 mm)
  color("darkgreen") difference() {
    translate([0,0,pcb_bot]) cube([120,140,pcb_t]);
    for (h = holes) translate([h[0], h[1], 0]) cylinder(d=3.2, h=20);
  }
  parts = [ // [x0,y0,x1,y1 (board coords), height, colour]
    [142,100,178,125.5, 3.2, "silver"],                                   // U3 ESP32-S3
    [113.95,144.05,134.05,159.95,15.5,"royalblue"],                       // K1
    [113.95,168.05,134.05,183.95,15.5,"royalblue"],                       // K2
    [96.6,188.3,116.8,211.7,16.7,"limegreen"],                            // J5  power (WAGO 2604-1104)
    [98.3,145.56,113.8,158.56,12.75,"limegreen"],                         // J11 OUT1  (WAGO 2601-1103)
    [98.3,169.56,113.8,182.56,12.75,"limegreen"],                         // J12 OUT2  (WAGO 2601-1103)
    [205,128.63,220.5,145.13,12.75,"limegreen"],                          // J10 inputs (WAGO 2601-1104)
    [204.8,147.8,219.2,161.2,13.5,"dimgray"],                             // J8 Truma RJ12
    [204.8,164.8,219.2,178.2,13.5,"dimgray"],                             // J9 Truma RJ12
    [120.21,224.16,134.38,237.83,9.5,"black"],                            // J4 ST1 EBL (Micro-Fit 2x3)
    [135.47,225.54,158.13,236.45,7.5,"black"],                            // J6 ST2 fresh (Micro-Fit 1x6)
    [159.17,225.54,178.83,236.45,7.5,"black"],                            // J7 ST3 grey (Micro-Fit 1x5)
    [109.5,233,118.1,240.46,3.3,"silver"],                                // J2 USB-C tablet
    [115.68,99.54,124.32,107,3.3,"silver"],                               // J1 USB-C programming
    [188.25,104.2,195.75,109.8,2.5,"beige"],[199.25,104.2,206.75,109.8,2.5,"beige"], // SW1 RESET, SW2 BOOT
    [180.3,229.85,190,240.2,3.5,"beige"],                                 // SW3 12 V toggle
    [124.02,192.83,136.22,200.93,10.2,"darkslategray"],                   // U1 TSR-1
    [189.1,211.15,199.9,223.85,4,"gray"],[200,218.5,205,223.5,10,"black"],// L80, C82
    [208.96,217,211.36,219,0.6,"white"] ];                                // U91 SHT40
  for (p = parts) color(p[5]) box([cx(p[0]), cy(p[3]), pcb_top], [cx(p[2]), cy(p[1]), pcb_top+p[4]]);
  for (l = leds) color(l == leds[0] ? "lime" : "deepskyblue") translate([l[0]-0.8, l[1]-0.4, pcb_top]) cube([1.6,0.8,1.2]);
}

// ---------------- output ------------------------------------------
if (part == "tray")         tray();
else if (part == "lid")     translate([0,0,height]) rotate([180,0,0]) lid();   // print top down
else if (part == "plate")   translate([0,0,plate_t]) rotate([90,0,0]) translate([0,-yf,0]) plate(); // face down
else if (part == "pushrod") pushrod();
else if (part == "board")   board_dummy();
else if (part == "open") {
  color("lightgray") tray(); board_dummy(); color("dimgray", 0.95) plate();
  color("lightskyblue") for (l = leds) ycyl(l[0], led_z, yf-plate_t, l[1], pipe_d);
}
else {
  color("lightgray") tray(); board_dummy();
  color("lightgray", 0.35) lid();
  color("dimgray") plate();
  color("lightskyblue") for (l = leds) ycyl(l[0], led_z, yf-plate_t, l[1], pipe_d);
  color("orange") ycyl(sw_pos[0], sw_pos[1], yf-plate_t-2, -0.3, 3.4);
}
echo(str("Outside: ", x1-x0, " × ", height, " mm; depth ", yb-yf, " mm behind the plate's back face, ",
         yb-yf+plate_t, " mm overall; plate ", x1-x0+2*flange, " × ", height+2*flange_tb, " mm"));
