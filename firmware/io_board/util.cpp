// Shared helpers: debug log (kept over a restart), JSON, text.
#include "common.h"
#include <stdarg.h>

Preferences prefs;
Print *out = &Serial;

// Debug log of the links (Bluetooth, Wi-Fi, updates) and device events, newest DLOG_N lines.
// Kept in RTC memory that a restart does not clear (only a power cut erases it).
#define DLOG_N 64
#define DLOG_W 96
#define DLOG_MAGIC 0x444C4F47UL
RTC_NOINIT_ATTR static char dlogLines[DLOG_N][DLOG_W];
RTC_NOINIT_ATTR static uint16_t dlogHead, dlogCount;
RTC_NOINIT_ATTR static uint32_t dlogTotal, dlogMagic;
static uint32_t dlogMark = 0;                  // lines handed to the Pi ("dlog new")
static portMUX_TYPE dlogMux = portMUX_INITIALIZER_UNLOCKED;

void dlogInit(bool keep) {
  if (!keep || dlogMagic != DLOG_MAGIC || dlogHead >= DLOG_N || dlogCount > DLOG_N) {
    dlogHead = 0; dlogCount = 0; dlogTotal = 0; dlogMagic = DLOG_MAGIC;
  }
  dlogMark = dlogTotal >= dlogCount ? dlogTotal - dlogCount : 0;
}

uint16_t dlogLineCount() { return dlogCount; }

void dlogClear() {
  portENTER_CRITICAL(&dlogMux);
  dlogCount = 0; dlogHead = 0;
  portEXIT_CRITICAL(&dlogMux);
}

void dlog(const char *fmt, ...) {
  char buf[DLOG_W];
  uint32_t t = millis() / 1000;
  int n = snprintf(buf, sizeof(buf), "%02lu:%02lu:%02lu ", (unsigned long)(t / 3600), (unsigned long)(t / 60 % 60), (unsigned long)(t % 60));
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf + n, sizeof(buf) - n, fmt, ap);
  va_end(ap);
  portENTER_CRITICAL(&dlogMux);
  memcpy(dlogLines[(dlogHead + dlogCount) % DLOG_N], buf, sizeof(buf));
  if (dlogCount < DLOG_N) dlogCount++; else dlogHead = (dlogHead + 1) % DLOG_N;
  dlogTotal++;
  portEXIT_CRITICAL(&dlogMux);
}

String dlogText() {
  uint32_t t = millis() / 1000;
  String o = "I/O board log, firmware " FW_VERSION ", uptime now " + String(t / 3600) + "h" + String(t / 60 % 60) + "m" + String(t % 60) + "s\n";
  char line[DLOG_W];
  for (uint16_t i = 0; ; i++) {
    portENTER_CRITICAL(&dlogMux);
    bool more = i < dlogCount;
    if (more) memcpy(line, dlogLines[(dlogHead + i) % DLOG_N], sizeof(line));
    portEXIT_CRITICAL(&dlogMux);
    if (!more) break;
    line[DLOG_W - 1] = 0;
    o += line; o += '\n';
  }
  return o;
}

// The lines the Pi has not fetched yet
String dlogNew() {
  String o = "dlog new";
  char line[DLOG_W];
  portENTER_CRITICAL(&dlogMux);
  uint32_t total = dlogTotal, first = dlogTotal - dlogCount;
  uint32_t from = dlogMark > first ? dlogMark : first;
  if (total - from > 60) from = total - 60;
  uint32_t skipped = from > dlogMark ? from - dlogMark : 0;
  dlogMark = total;
  portEXIT_CRITICAL(&dlogMux);
  if (skipped) o += "\n(" + String(skipped) + " older lines not fetched)";
  for (uint32_t i = from; i < total; i++) {
    portENTER_CRITICAL(&dlogMux);
    bool ok = i >= dlogTotal - dlogCount;
    if (ok) memcpy(line, dlogLines[(dlogHead + (i - (dlogTotal - dlogCount))) % DLOG_N], sizeof(line));
    portEXIT_CRITICAL(&dlogMux);
    if (!ok) continue;
    line[DLOG_W - 1] = 0;
    o += '\n'; o += line;
  }
  return o;
}

// a command for the log, without passwords
String dlogCmd(const String &c) {
  if (c.startsWith("wifi pass")) return "wifi pass ***";
  int tab = c.indexOf('\t');
  String x = tab < 0 ? c : c.substring(0, tab) + " (+password)";
  return x.length() > 70 ? x.substring(0, 70) + "..." : x;
}

String jsonEsc(String v) { v.replace("\\", "\\\\"); v.replace("\"", "\\\""); return v; }
String jsonF(float v, int d) { return isnan(v) || isinf(v) ? String("null") : String(v, d); }
const char *jb(bool b) { return b ? "true" : "false"; }

float medianOf(float *v, size_t n) {
  for (size_t i = 1; i < n; i++) {
    float x = v[i];
    size_t j = i;
    while (j > 0 && v[j - 1] > x) { v[j] = v[j - 1]; j--; }
    v[j] = x;
  }
  return v[n / 2];
}

void splitWord(const String &s, String &first, String &rest) {
  String t = s; t.trim();
  int sp = t.indexOf(' ');
  first = sp < 0 ? t : t.substring(0, sp);
  rest = sp < 0 ? String() : t.substring(sp + 1);
  rest.trim();
}

bool cleanName(String &name) {
  name.trim();
  if (name.length() == 0 || name.length() > 32) return false;
  for (size_t k = 0; k < name.length(); k++)
    if ((uint8_t)name[k] < 32 || name[k] == '"' || name[k] == '\\') return false;
  return true;
}

bool Debounce::update(bool raw) {
  uint32_t now = millis();
  if (raw != cand) { cand = raw; since = now; return false; }
  if (cand != state && now - since >= DEBOUNCE_MS) { state = cand; return true; }
  return false;
}
