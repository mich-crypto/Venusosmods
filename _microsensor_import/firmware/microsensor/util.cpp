// Helpers: a small debug log in RAM, JSON text.
#include "common.h"
#include <stdarg.h>

Preferences prefs;
NodeType nodeType = NODE_UNKNOWN;
String nodeId;
String detectNote;
uint32_t rebootAt = 0;

#define DLOG_N 40
#define DLOG_W 96
static char dlogLines[DLOG_N][DLOG_W];
static uint16_t dlogHead = 0, dlogCount = 0;

void dlog(const char *fmt, ...) {
  char buf[DLOG_W];
  uint32_t t = millis() / 1000;
  int n = snprintf(buf, sizeof(buf), "%02lu:%02lu:%02lu ", (unsigned long)(t / 3600), (unsigned long)(t / 60 % 60), (unsigned long)(t % 60));
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf + n, sizeof(buf) - n, fmt, ap);
  va_end(ap);
  Serial.println(buf);
  memcpy(dlogLines[(dlogHead + dlogCount) % DLOG_N], buf, sizeof(buf));
  if (dlogCount < DLOG_N) dlogCount++; else dlogHead = (dlogHead + 1) % DLOG_N;
}

String dlogText() {
  String o = "microsensor " FW_VERSION " (" + String(nodeTypeName(nodeType)) + ", " + nodeId + ")\n";
  for (uint16_t i = 0; i < dlogCount; i++) { o += dlogLines[(dlogHead + i) % DLOG_N]; o += '\n'; }
  return o;
}

String jsonEsc(const String &v) {
  String o;
  o.reserve(v.length() + 4);
  for (size_t i = 0; i < v.length(); i++) {
    char c = v[i];
    if (c == '"' || c == '\\') { o += '\\'; o += c; }
    else if (c == '\n') o += "\\n";
    else if ((uint8_t)c < 0x20) o += ' ';
    else o += c;
  }
  return o;
}

String jsonF(float v, int d) { return isnan(v) ? String("null") : String(v, d); }
const char *jb(bool b) { return b ? "true" : "false"; }
String hex32(uint32_t v) { char b[9]; snprintf(b, sizeof(b), "%08lx", (unsigned long)v); return b; }
