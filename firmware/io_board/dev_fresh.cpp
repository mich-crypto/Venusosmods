// Fresh water tank: hydrostatic pressure sensor on ST2 (GPIO4), filter, calibration, tanks.
// The board's 10 k / 1 M input is in DIVIDER_RATIO.
#include "devices.h"

// Wheel-arch tank from docs/io-extension/tank/tank-drawing.jpg (tools/tank_wheelarch.py), nominal 100 L
static const TankPoint DEFAULT_TABLE[] = {
  {0.0f, 0.0f}, {20.0f, 0.8f}, {40.0f, 1.6f}, {60.0f, 2.4f}, {80.0f, 3.3f}, {100.0f, 4.1f},
  {120.0f, 5.0f}, {140.0f, 5.9f}, {160.0f, 6.9f}, {180.0f, 7.8f}, {200.0f, 8.9f}, {220.0f, 9.9f},
  {240.0f, 11.1f}, {260.0f, 12.3f}, {280.0f, 13.6f}, {300.0f, 14.9f}, {320.0f, 16.4f}, {340.0f, 18.0f},
  {350.0f, 18.9f}, {360.0f, 19.9f}, {380.0f, 22.5f}, {400.0f, 26.1f}, {420.0f, 30.5f}, {440.0f, 35.2f},
  {460.0f, 39.9f}, {465.0f, 41.1f}, {480.0f, 45.1f}, {500.0f, 50.4f}, {520.0f, 55.8f}, {540.0f, 61.2f},
  {560.0f, 66.5f}, {580.0f, 71.9f}, {600.0f, 77.2f}, {620.0f, 82.6f}, {640.0f, 87.9f}, {660.0f, 93.3f},
  {680.0f, 98.7f}, {685.0f, 100.0f},
};
static const size_t DEFAULT_N = sizeof(DEFAULT_TABLE) / sizeof(DEFAULT_TABLE[0]);

static TankPoint table[MAX_POINTS];
static size_t tablePoints = 0;
static float zeroOffsetMm = ZERO_OFFSET_MM;

float emaHeight = NAN, lastSignal = 0.0f, lastRawHeight = NAN, activity = 0.0f;
bool fault = false, sloshing = false, filling = false, draining = false, fillFast = false;
static float trend[TREND_SAMPLES];
static uint8_t trendCount = 0, trendIdx = 0;
static float ftMedian = NAN, ftRate = 0.0f;
static uint8_t ftCount = 0;

static uint32_t fastUntil = 0;
static bool fastMode() { return fastUntil && (int32_t)(fastUntil - millis()) > 0; }
static float simHeight = NAN;
static uint32_t simSince = 0, simUntil = 0;
static bool advNow = false;

bool fresh_simActive() {
  if (!isnan(simHeight) && (int32_t)(simUntil - millis()) <= 0) simHeight = NAN;
  return !isnan(simHeight);
}

float capacityL() { return table[tablePoints - 1].litres; }

static float litresToHeight(float l) {
  if (l <= table[0].litres) return table[0].mm;
  for (size_t i = 1; i < tablePoints; i++) {
    if (l <= table[i].litres) {
      const TankPoint &a = table[i - 1], &b = table[i];
      if (b.litres <= a.litres) return b.mm;
      return a.mm + (b.mm - a.mm) * (l - a.litres) / (b.litres - a.litres);
    }
  }
  return table[tablePoints - 1].mm;
}

float heightToLitres(float mm) {
  if (mm <= table[0].mm) return table[0].litres;
  for (size_t i = 1; i < tablePoints; i++) {
    if (mm <= table[i].mm) {
      const TankPoint &a = table[i - 1], &b = table[i];
      return a.litres + (b.litres - a.litres) * (mm - a.mm) / (b.mm - a.mm);
    }
  }
  return capacityL();
}

static float mvToSignal(float mv) { return mv / 1000.0f * DIVIDER_RATIO; }
static float signalToHeight(float s) {
  return (s - SIGNAL_AT_ZERO) / (SIGNAL_AT_FULL - SIGNAL_AT_ZERO) * SENSOR_RANGE_MM + zeroOffsetMm;
}

static float readBurstMedianMv() {
  static float buf[BURST_SAMPLES];
  for (size_t i = 0; i < BURST_SAMPLES; i++) {
    buf[i] = (float)analogReadMilliVolts(PIN_PRESSURE);
    delayMicroseconds(300);
  }
  return medianOf(buf, BURST_SAMPLES);
}

// Fill mode: a rolling median and its rise over FILLTRACK_WIN_S seconds
static void fillTrack(float h) {
  static float buf[FILLTRACK_N], hist[FILLTRACK_WIN_S + 1];
  static uint8_t n = 0, i = 0, histN = 0, histI = 0, tick = 0;
  buf[i] = h; i = (i + 1) % FILLTRACK_N; if (n < FILLTRACK_N) n++;
  ftCount = n;
  float tmp[FILLTRACK_N];
  for (uint8_t k = 0; k < n; k++) tmp[k] = buf[k];
  ftMedian = medianOf(tmp, n);
  if (++tick < 1000 / SAMPLE_PERIOD_MS) return;
  tick = 0;
  hist[histI] = ftMedian; histI = (histI + 1) % (FILLTRACK_WIN_S + 1);
  if (histN < FILLTRACK_WIN_S + 1) { histN++; fillFast = false; return; }
  float oldest = hist[histI], mid = hist[(histI + FILLTRACK_WIN_S / 2) % (FILLTRACK_WIN_S + 1)];
  float rise = ftMedian - oldest;
  ftRate = rise / FILLTRACK_WIN_S;
  if (!fillFast) {
    fillFast = rise > FILLTRACK_ENTER_MM && mid - oldest > FILLTRACK_ENTER_MM / 4 && ftMedian - mid > FILLTRACK_ENTER_MM / 4;
    if (fillFast) { filling = true; draining = false; dlog("filling: fast tracking on (+%.1f mm in %d s)", rise, FILLTRACK_WIN_S); }
  } else if (rise < FILLTRACK_EXIT_MM) {
    fillFast = false;
    dlog("filling stopped: normal filter");
  }
}

static void sampleLevel() {
  if (fresh_simActive()) {
    emaHeight = lastRawHeight = simHeight;
    fault = sloshing = false;
    activity = 0.0f;
    return;
  }
  lastSignal = mvToSignal(readBurstMedianMv());
  fault = lastSignal < SIGNAL_FAULT_LOW || lastSignal > SIGNAL_FAULT_HIGH;
  if (fault) return;
  float h = signalToHeight(lastSignal);
  lastRawHeight = h;
  if (isnan(emaHeight)) { emaHeight = h; return; }
  if (fastMode()) { emaHeight = h; activity = 0.0f; sloshing = false; return; }
  fillTrack(h);
  if (fillFast) {
    sloshing = false;
    activity = 0.0f;
    float lag = (ftCount - 1) / 2.0f * SAMPLE_PERIOD_MS / 1000.0f;
    emaHeight += EMA_ALPHA_FILL * (ftMedian + max(ftRate, 0.0f) * lag - emaHeight);
    return;
  }
  activity += ACTIVITY_ALPHA * (fabsf(h - emaHeight) - activity);
  if (!sloshing && activity > SLOSH_ENTER_MM) sloshing = true;
  else if (sloshing && activity < SLOSH_EXIT_MM) sloshing = false;
  emaHeight += (sloshing ? EMA_ALPHA_SLOSH : EMA_ALPHA_CALM) * (h - emaHeight);
}

static void updateTrend() {
  if (fault || isnan(emaHeight)) return;
  trend[trendIdx] = emaHeight;
  trendIdx = (trendIdx + 1) % TREND_SAMPLES;
  if (trendCount < TREND_SAMPLES) trendCount++;
  if (trendCount < TREND_SAMPLES) { filling = draining = false; return; }
  float minutes = (TREND_SAMPLES - 1) * TREND_PERIOD_MS / 60000.0f;
  float rate = (emaHeight - trend[trendIdx]) / minutes;
  filling = fillFast || (!sloshing && rate > FILL_RATE_MM_MIN);
  draining = !sloshing && rate < -DRAIN_RATE_MM_MIN;
}

// ------------------------------------------------------------- tanks in flash
//   NVS "tank":  zero float, sel char (-1 = built-in)     NVS "tanks": nm<i> name, pt<i> TankPoint[]
static int8_t activeTank = -1;
static String tankNames[MAX_TANKS];
static float tankCaps[MAX_TANKS];

static bool tableValid(const TankPoint *t, size_t n) {
  if (n < 2 || n > MAX_POINTS) return false;
  for (size_t i = 1; i < n; i++)
    if (!(t[i].mm > t[i - 1].mm) || t[i].litres < t[i - 1].litres) return false;
  return t[n - 1].litres > 0;
}

static size_t readTank(int i, TankPoint *t) {
  String k = "pt" + String(i);
  prefs.begin("tanks", true);
  size_t bytes = prefs.isKey(k.c_str()) ? prefs.getBytesLength(k.c_str()) : 0;
  size_t n = bytes / sizeof(TankPoint);
  if (n < 2 || n > MAX_POINTS || prefs.getBytes(k.c_str(), t, n * sizeof(TankPoint)) != n * sizeof(TankPoint)) n = 0;
  prefs.end();
  return n && tableValid(t, n) ? n : 0;
}

static void writeTank(int i, const String &name, const TankPoint *t, size_t n) {
  prefs.begin("tanks", false);
  if (n) { prefs.putString(("nm" + String(i)).c_str(), name); prefs.putBytes(("pt" + String(i)).c_str(), t, n * sizeof(TankPoint)); }
  else { prefs.remove(("nm" + String(i)).c_str()); prefs.remove(("pt" + String(i)).c_str()); }
  prefs.end();
}

static void loadTankList() {
  TankPoint t[MAX_POINTS];
  for (int i = 0; i < MAX_TANKS; i++) {
    size_t n = readTank(i, t);
    prefs.begin("tanks", true);
    tankNames[i] = n ? prefs.getString(("nm" + String(i)).c_str(), "") : String();
    prefs.end();
    if (n && !tankNames[i].length()) tankNames[i] = "Tank " + String(i + 1);
    tankCaps[i] = n ? t[n - 1].litres : 0;
  }
}

static void saveActiveTank() { prefs.begin("tank", false); prefs.putChar("sel", activeTank); prefs.end(); }
static void saveZero() { prefs.begin("tank", false); prefs.putFloat("zero", zeroOffsetMm); prefs.end(); }

static bool useTank(int i) {
  if (i < 0) {
    tablePoints = DEFAULT_N;
    memcpy(table, DEFAULT_TABLE, sizeof(DEFAULT_TABLE));
  } else {
    TankPoint t[MAX_POINTS];
    size_t n = i < MAX_TANKS ? readTank(i, t) : 0;
    if (!n) return false;
    memcpy(table, t, n * sizeof(TankPoint));
    tablePoints = n;
  }
  activeTank = i;
  return true;
}

static String activeTankName() { return activeTank < 0 ? String(BUILTIN_TANK_NAME) : tankNames[activeTank]; }

static void loadCalibration() {
  useTank(-1);
  prefs.begin("tank", true);
  zeroOffsetMm = prefs.getFloat("zero", ZERO_OFFSET_MM);
  int8_t sel = prefs.getChar("sel", -1);
  prefs.end();
  loadTankList();
  if (!useTank(sel)) useTank(-1);
  Serial.printf("Tank: %s, %u points, %.1f L, zero offset %.1f mm\n",
                activeTankName().c_str(), (unsigned)tablePoints, capacityL(), zeroOffsetMm);
}

// Average the unfiltered height over a few seconds while the water is calm (blocks the loop)
static bool measureSteadyHeight(float &result, uint32_t ms = 5000) {
  if (sloshing) { out->println("Water is still moving (SLOSH) - wait until it settles and try again."); return false; }
  double sum = 0;
  uint32_t n = 0;
  float lo = 1e9f, hi = -1e9f;
  for (uint32_t t0 = millis(); millis() - t0 < ms; ) {
    sampleLevel();
    if (fault) { out->println("Sensor fault - check wiring."); return false; }
    sum += lastRawHeight; n++;
    lo = min(lo, lastRawHeight); hi = max(hi, lastRawHeight);
    for (uint32_t t1 = millis(); millis() - t1 < SAMPLE_PERIOD_MS; ) { led_poll(); delay(5); }
  }
  result = (float)(sum / n);
  out->printf("  measured %.1f mm (spread %.1f mm over %u bursts)\n", result, hi - lo, (unsigned)n);
  if (hi - lo > 4 * SLOSH_EXIT_MM) { out->println("  spread is large - the level was still changing. Wait and repeat."); return false; }
  return true;
}

static TankPoint calPts[MAX_POINTS];
static size_t calCount = 0;
static float calTotal = 0;
static bool calActive = false;

static void printTable(const TankPoint *t, size_t n) {
  out->println("  #   height mm   litres");
  for (size_t i = 0; i < n; i++) out->printf("  %-3u %9.1f %8.1f\n", (unsigned)i, t[i].mm, t[i].litres);
}

static void calAppend(float mm, float litres) {
  if (calCount >= MAX_POINTS) { out->println("Table full."); return; }
  if (calCount > 0 && mm <= calPts[calCount - 1].mm) {
    out->printf("Height %.1f mm is not above the previous point (%.1f mm) - not added. "
                "Add more water per step, or check the sensor.\n", mm, calPts[calCount - 1].mm);
    return;
  }
  calPts[calCount++] = { mm, litres };
  calTotal = litres;
  out->printf("Point %u: %.1f mm = %.1f L\n", (unsigned)(calCount - 1), mm, litres);
}

// --------------------------------------------------------------- the device

void fresh_begin() {
  loadCalibration();
  pinMode(PIN_PRESSURE, INPUT);
  for (int i = 0; i < 8; i++) { sampleLevel(); delay(20); }
}

void fresh_poll() {
  static uint32_t tSample = 0, tTrend = 0;
  uint32_t now = millis();
  if (advNow) { advNow = false; sampleLevel(); }
  if (now - tSample >= SAMPLE_PERIOD_MS) { tSample = now; sampleLevel(); }
  if (now - tTrend >= TREND_PERIOD_MS) { tTrend = now; updateTrend(); }
  static uint32_t tLog = 0;
  if (serialLog && now - tLog >= STATUS_LOG_MS) {
    tLog = now;
    float height = isnan(emaHeight) ? 0.0f : max(0.0f, emaHeight), litres = heightToLitres(height);
    Serial.printf("signal=%.3f height=%.1fmm litres=%.1f level=%.1f%% temp=%.1f temp2=%.1f vbat=%.2f%s%s%s%s\n",
                  lastSignal, height, litres, capacityL() > 0 ? litres / capacityL() * 100.0f : 0.0f, temp_c(0), temp_c(1),
                  power_volts(), sloshing ? " SLOSH" : "", filling ? " FILLING" : "", draining ? " DRAINING" : "",
                  fault || isnan(emaHeight) ? " FAULT" : "");
  }
}

String fresh_liveJson() {
  float h = isnan(emaHeight) ? NAN : max(0.0f, emaHeight);
  String j = "{\"s\":" + jsonF(lastSignal, 3) + ",\"u\":\"V\"";
  j += ",\"raw\":" + jsonF(lastRawHeight) + ",\"h\":" + jsonF(h);
  j += ",\"l\":" + (isnan(h) ? String("null") : String(heightToLitres(h), 1));
  j += ",\"fault\":" + String(fault ? 1 : 0);
  j += grey_liveFields();
  j += ",\"fast\":" + String(fastMode() ? (unsigned long)((fastUntil - millis()) / 1000) : 0UL) + "}";
  return j;
}

static void jsonPoints(String &j, const char *key, const TankPoint *t, size_t n) {
  j += '"'; j += key; j += "\":[";
  for (size_t i = 0; i < n; i++) {
    if (i) j += ',';
    j += '['; j += String(t[i].mm, 1); j += ','; j += String(t[i].litres, 1); j += ']';
  }
  j += ']';
}

// The tank fields of /api/status for the water driver (starts with a key, ends without a comma)
void fresh_statusJson(String &j) {
  float height = isnan(emaHeight) ? NAN : max(0.0f, emaHeight);
  float litres = isnan(height) ? NAN : heightToLitres(height);
  if (fresh_simActive())
    j += "\"sim_mm\":" + jsonF(simHeight) + ",\"sim_ms\":" + String(millis() - simSince) + ",\"sim_left_s\":" + String((simUntil - millis()) / 1000) + ",";
  j += "\"signal\":" + jsonF(lastSignal, 3) + ",\"signal_unit\":\"V\"";
  j += ",\"height_mm\":" + jsonF(height) + ",\"raw_height_mm\":" + jsonF(lastRawHeight) + ",\"zero_mm\":" + jsonF(zeroOffsetMm);
  j += ",\"fast_s\":" + String(fastMode() ? (unsigned long)((fastUntil - millis()) / 1000) : 0UL);
  j += ",\"litres\":" + jsonF(litres) + ",\"capacity\":" + jsonF(capacityL());
  j += ",\"level\":" + jsonF(isnan(litres) ? NAN : litres / capacityL() * 100.0f);
  j += String(",\"fault\":") + jb(fault || isnan(emaHeight)) + ",\"sloshing\":" + jb(sloshing);
  j += String(",\"filling\":") + jb(filling) + ",\"draining\":" + jb(draining);
  j += ",\"tank\":" + String(activeTank + 1) + ",\"tanks\":[{\"n\":0,\"name\":\"" BUILTIN_TANK_NAME "\",\"cap\":" +
       String(DEFAULT_TABLE[DEFAULT_N - 1].litres, 1) + "}";
  for (int i = 0; i < MAX_TANKS; i++)
    if (tankNames[i].length()) j += ",{\"n\":" + String(i + 1) + ",\"name\":\"" + jsonEsc(tankNames[i]) + "\",\"cap\":" + String(tankCaps[i], 1) + "}";
  j += String("],\"cal_active\":") + jb(calActive) + ",";
  jsonPoints(j, "cal_points", calPts, calActive ? calCount : 0);
  j += ',';
  jsonPoints(j, "table", table, tablePoints);
}

String fresh_json() {
  float h = isnan(emaHeight) ? NAN : max(0.0f, emaHeight);
  float l = isnan(h) ? NAN : heightToLitres(h);
  return "{\"mm\":" + jsonF(h) + ",\"l\":" + jsonF(l) + ",\"cap\":" + jsonF(capacityL()) +
         ",\"pct\":" + jsonF(isnan(l) ? NAN : l / capacityL() * 100.0f) + ",\"v\":" + jsonF(lastSignal, 3) +
         ",\"fault\":" + jb(fault || isnan(emaHeight)) + ",\"slosh\":" + jb(sloshing) +
         ",\"fill\":" + jb(filling) + ",\"drain\":" + jb(draining) + ",\"sim\":" + jb(fresh_simActive()) +
         ",\"tank\":\"" + jsonEsc(activeTankName()) + "\"}";
}

const char *fresh_help() {
  return
    "Fresh water (pressure sensor, ST2):\n"
    "  status              current reading and active table\n"
    "  live                raw reading as JSON (the Pi's live view)\n"
    "  fast / fast off     test mode: no smoothing for 15 min (bench tests)\n"
    "  sim <mm> | <n>%     broadcast this level instead of the sensor (15 min); sim off\n"
    "  zero                tank EMPTY: make the current height read 0 mm;  zero <mm> by hand\n"
    "  cal start           tank EMPTY: start a new table with 0 L at the current height\n"
    "  cal add <litres>    after pouring <litres> in and waiting ~30 s: record a point\n"
    "  cal point <mm> <L> | cal undo | cal show | cal save [name] | cal cancel\n"
    "  table               print the active table as code for the sketch\n"
    "  tank                list the tanks (* = in use); tank use <n> (0 = built-in)\n"
    "  tank rename <n> <name> | tank delete <n>\n"
    "  reset               built-in tank and zero offset 0 (saved tanks are kept)\n";
}

bool fresh_cmd(const String &cmd, String &rest) {
  if (cmd == "status") {
    out->printf("signal=%.3f V raw height=%.1f mm filtered=%.1f mm zero offset=%.1f mm litres=%.1f/%.1f%s%s\n",
                lastSignal, lastRawHeight, emaHeight, zeroOffsetMm, heightToLitres(max(0.0f, emaHeight)), capacityL(),
                sloshing ? " SLOSH" : "", fault ? " FAULT" : "");
    printTable(table, tablePoints);
  } else if (cmd == "live") {
    out->print(fresh_liveJson());
  } else if (cmd == "fast") {
    if (rest == "off") { fastUntil = 0; out->println("Test mode off: normal smoothing again."); }
    else { fastUntil = nonZero(millis() + FAST_MODE_MS); out->println("Test mode on for 15 minutes: the level follows the signal at once (no smoothing)."); }
  } else if (cmd == "sim") {
    if (rest == "off" || rest.length() == 0) {
      bool was = fresh_simActive();
      simHeight = NAN; emaHeight = NAN; advNow = true;
      out->println(was ? "Simulation off: the sensor again." : "No simulation running.");
      return true;
    }
    float mm = rest.endsWith("%") ? litresToHeight(constrain(rest.toFloat(), 0.0f, 100.0f) * capacityL() / 100.0f) : rest.toFloat();
    if (mm < 0 || mm > 5000) { out->println("Usage: sim <mm> | sim <percent>% | sim off"); return true; }
    simHeight = mm; simSince = millis(); simUntil = simSince + SIM_MS; advNow = true;
    out->printf("Simulating %.0f mm = %.1f L (%.0f %%), sent now. Watch Venus OS.\n", mm, heightToLitres(mm), heightToLitres(mm) / capacityL() * 100.0f);
  } else if (cmd == "zero") {
    float h;
    if (rest.length()) zeroOffsetMm = rest.toFloat();
    else { if (!measureSteadyHeight(h)) return true; zeroOffsetMm -= h; }
    saveZero();
    emaHeight = NAN;
    out->printf("Zero offset %.1f mm stored.\n", zeroOffsetMm);
  } else if (cmd == "cal") {
    String sub, arg; splitWord(rest, sub, arg); sub.toLowerCase();
    if (sub == "start") {
      float h;
      if (!measureSteadyHeight(h)) return true;
      calCount = 0; calActive = true;
      calAppend(h, 0.0f);
      out->println("Now pour in a known amount, wait ~30 s, then: cal add <litres>");
    } else if (sub == "add" || sub == "point") {
      if (!calActive) { calActive = true; calCount = 0; calTotal = 0; }
      if (sub == "add") {
        float l = arg.toFloat();
        if (l <= 0) { out->println("Usage: cal add <litres poured in this step>"); return true; }
        float h;
        if (!measureSteadyHeight(h)) return true;
        calAppend(h, calTotal + l);
      } else {
        String a, b; splitWord(arg, a, b);
        if (!b.length()) { out->println("Usage: cal point <mm> <total litres>"); return true; }
        calAppend(a.toFloat(), b.toFloat());
      }
    } else if (sub == "undo") {
      if (calCount) { calCount--; calTotal = calCount ? calPts[calCount - 1].litres : 0; }
      printTable(calPts, calCount);
    } else if (sub == "show") {
      printTable(calPts, calCount);
      out->printf("  total so far: %.1f L\n", calTotal);
    } else if (sub == "save") {
      if (!tableValid(calPts, calCount)) { out->println("Need at least 2 points with rising height and litres."); return true; }
      String name = arg.length() ? arg.substring(0, 32) : String();
      int slot = -1;
      for (int i = 0; i < MAX_TANKS && name.length(); i++) if (tankNames[i] == name) slot = i;
      for (int i = 0; i < MAX_TANKS && slot < 0; i++) if (!tankNames[i].length()) slot = i;
      if (slot < 0) { out->printf("All %d tank places are used: delete one first (tank delete <n>).\n", MAX_TANKS); return true; }
      if (!name.length()) name = "Tank " + String(slot + 1);
      writeTank(slot, name, calPts, calCount);
      loadTankList(); useTank(slot); saveActiveTank();
      emaHeight = NAN; calActive = false;
      out->printf("Saved as tank %d '%s': %u points, %.1f L. It is in use now.\n", slot + 1, name.c_str(), (unsigned)tablePoints, capacityL());
    } else if (sub == "cancel") {
      calActive = false; calCount = 0;
      out->println("Calibration discarded.");
    } else {
      out->println("cal start | add <L> | point <mm> <L> | undo | show | save | cancel");
    }
  } else if (cmd == "table") {
    out->println("// paste into DEFAULT_TABLE in dev_fresh.cpp:");
    for (size_t i = 0; i < tablePoints; i++) out->printf("  { %6.1ff, %6.1ff },\n", table[i].mm, table[i].litres);
    out->printf("// zero offset: #define ZERO_OFFSET_MM %.1ff\n", zeroOffsetMm);
  } else if (cmd == "tank") {
    String sub, arg; splitWord(rest, sub, arg); sub.toLowerCase();
    String num, txt; splitWord(arg, num, txt);
    int n = num.toInt();
    bool saved = n >= 1 && n <= MAX_TANKS && tankNames[n - 1].length();
    if (sub == "use") {
      if (num != "0" && !saved) { out->println("Usage: tank use <n>   (0 = built-in, see: tank)"); return true; }
      useTank(n - 1); saveActiveTank(); emaHeight = NAN;
      out->printf("Using tank %d '%s' (%.1f L).\n", n, activeTankName().c_str(), capacityL());
    } else if (sub == "rename") {
      if (!saved || !txt.length()) { out->println("Usage: tank rename <n> <name>   (saved tanks only)"); return true; }
      TankPoint t[MAX_POINTS];
      size_t k = readTank(n - 1, t);
      writeTank(n - 1, txt.substring(0, 32), t, k);
      loadTankList();
      out->printf("Tank %d is now '%s'.\n", n, tankNames[n - 1].c_str());
    } else if (sub == "delete") {
      if (!saved) { out->println("Usage: tank delete <n>   (saved tanks only)"); return true; }
      String was = tankNames[n - 1];
      writeTank(n - 1, "", nullptr, 0);
      loadTankList();
      if (activeTank == n - 1) { useTank(-1); saveActiveTank(); emaHeight = NAN; }
      out->printf("Deleted tank %d '%s'. In use: %s.\n", n, was.c_str(), activeTankName().c_str());
    } else {
      out->printf("  %s0  %-24s %6.1f L  built-in\n", activeTank < 0 ? "*" : " ", BUILTIN_TANK_NAME, DEFAULT_TABLE[DEFAULT_N - 1].litres);
      for (int i = 0; i < MAX_TANKS; i++)
        if (tankNames[i].length()) out->printf("  %s%d  %-24s %6.1f L\n", activeTank == i ? "*" : " ", i + 1, tankNames[i].c_str(), tankCaps[i]);
      out->println("tank use <n> | rename <n> <name> | delete <n>");
    }
  } else if (cmd == "reset") {
    useTank(-1); saveActiveTank();
    zeroOffsetMm = ZERO_OFFSET_MM; saveZero();
    emaHeight = NAN;
    out->println("Built-in tank and zero offset back to the defaults. Saved tanks are kept (tank delete <n>).");
  } else {
    return false;
  }
  return true;
}
