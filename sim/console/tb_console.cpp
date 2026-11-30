// The console in rtl/xl/xl_console.sv against emu/console.cpp: the same key,
// mouse and command events go to both, and the bytes each sends to the
// processor must be the same, in the same order.
//   - keys down and up, alone and held together, the "all keys up" message;
//     a PC keyboard's repeats of a held key are dropped
//   - mouse buttons and motion
//   - the processor's commands (switchpack, brightness, volume) and replies
//   - the break: h-c-FUNCTION raises it once, after the key's bytes have
//     left; Function with one modifier, or none, does not
// Exit status 0 when everything matches.
#include <cstdint>
#include <cstdio>
#include <deque>
#include <vector>
#include "Vxl_console.h"
#include "console.h"
#include "keyboard.h"

static Vxl_console* top;
static Console model;
static std::vector<uint8_t> rtl_bytes, model_bytes;
static int breaks = 0, failures = 0;
static uint64_t ticks = 0;
static bool draining = true;   // the I/O board takes a byte every few cycles

static void tick() {
  top->tx_pop = 0;
  if (draining && top->tx_pending && ticks % 7 == 0) {
    rtl_bytes.push_back(top->tx_byte);
    top->tx_pop = 1;
  }
  top->clk = 0; top->eval();
  top->clk = 1; top->eval();
  if (top->brk) breaks++;
  top->key_strobe = 0; top->mouse_strobe = 0; top->rx_strobe = 0;
  ticks++;
}

static void settle() {
  for (int i = 0; i < 4000; i++) tick();
  while (model.to_cpu_pending()) model_bytes.push_back(model.to_cpu_next());
}

static void key(uint8_t code, bool down) {
  top->key_strobe = 1; top->key_down = down; top->key_code = code;
  tick();
  model.key(code, down);
}

static void command(uint8_t b) {
  top->rx_strobe = 1; top->rx_byte = b;
  tick();
  model.from_cpu(b);
  settle();   // the model answers at once; let the RTL's reply out before the next
}

static void check(const char* what) {
  settle();
  if (rtl_bytes != model_bytes) {
    failures++;
    printf("%s: the RTL sent", what);
    for (uint8_t b : rtl_bytes) printf(" %02x", b);
    printf("; the model");
    for (uint8_t b : model_bytes) printf(" %02x", b);
    printf("\n");
  }
  rtl_bytes.clear();
  model_bytes.clear();
}

static void expect_breaks(const char* what, int n) {
  bool m = model.break_pending;
  model.break_pending = false;
  if (breaks != n || m != (n != 0)) {
    failures++;
    printf("%s: %d break pulses from the RTL (model %s), expected %d\n", what, breaks, m ? "raised it" : "did not", n);
  }
  breaks = 0;
}

int main(int argc, char** argv) {
  Verilated::commandArgs(argc, argv);
  top = new Vxl_console;
  top->reset = 1;
  for (int i = 0; i < 4; i++) tick();
  top->reset = 0;

  // keys alone, and typed text with its shifts
  for (uint8_t k : {K_RETURN, K_SPACE, K_FUNCTION, K_SELECT, K_ESCAPE, K_LEFT_SHIFT, K_LEFT_HYPER}) {
    key(k, true); settle(); key(k, false);
    check("a key alone");
  }
  for (const char* p = "Hello Boot (+ 1 2)\r"; *p; p++) {
    uint8_t k; bool shift;
    if (!ascii_to_key(*p, k, shift)) continue;
    if (shift) key(K_LEFT_SHIFT, true);
    key(k, true); key(k, false);
    if (shift) key(K_LEFT_SHIFT, false);
    settle();
  }
  check("typed text");
  expect_breaks("typed text", 0);

  // a PC keyboard's typematic repeats of a held key, and a release of a key
  // that isn't down, say nothing
  key(K_SPACE, true);
  settle();
  top->key_strobe = 1; top->key_down = 1; top->key_code = K_SPACE; tick();
  top->key_strobe = 1; top->key_down = 1; top->key_code = K_SPACE; tick();
  settle();
  top->key_strobe = 1; top->key_down = 0; top->key_code = K_RETURN; tick();
  key(K_SPACE, false);
  check("a key repeating");

  // keys held together, released in another order
  key(K_LEFT_CONTROL, true); key(K_LEFT_META, true); key(K_ABORT, true);
  settle();
  key(K_LEFT_CONTROL, false); key(K_ABORT, false); key(K_LEFT_META, false);
  check("a chord");
  expect_breaks("c-m-Abort", 0);

  // the break: each Hyper with each Control
  for (uint8_t h : {K_LEFT_HYPER, K_RIGHT_HYPER})
    for (uint8_t c : {K_LEFT_CONTROL, K_RIGHT_CONTROL}) {
      key(h, true); key(c, true); key(K_FUNCTION, true);
      // not before the key's bytes have left: hold them back and look
      draining = false;
      for (int i = 0; i < 200; i++) tick();
      if (breaks) { failures++; printf("the break came before its bytes had left\n"); breaks = 0; }
      draining = true;
      key(K_FUNCTION, false); key(c, false); key(h, false);
      check("h-c-FUNCTION");
      expect_breaks("h-c-FUNCTION", 1);
    }
  // Function with Meta as well; with one modifier; with none
  key(K_LEFT_HYPER, true); key(K_LEFT_CONTROL, true); key(K_LEFT_META, true); key(K_FUNCTION, true);
  key(K_FUNCTION, false); key(K_LEFT_META, false); key(K_LEFT_CONTROL, false); key(K_LEFT_HYPER, false);
  check("h-c-m-FUNCTION");
  expect_breaks("h-c-m-FUNCTION", 1);
  for (uint8_t one : {K_LEFT_HYPER, K_LEFT_CONTROL, K_LEFT_META}) {
    key(one, true); key(K_FUNCTION, true); key(K_FUNCTION, false); key(one, false);
    check("Function with one modifier");
    expect_breaks("Function with one modifier", 0);
  }
  key(K_LEFT_HYPER, true); key(K_LEFT_CONTROL, true); key(K_HELP, true);
  key(K_HELP, false); key(K_LEFT_CONTROL, false); key(K_LEFT_HYPER, false);
  check("h-c-Help");
  expect_breaks("h-c-Help", 0);

  // the processor's commands: switchpack, brightness (asked and set), volume
  command(0x80);
  check("switchpack");
  for (uint8_t v : {0x00, 0x21, 0x00}) { command(0x90); command(v); }
  check("brightness");
  for (uint8_t v : {0x00, 0x15}) { command(0x92); command(v); }
  check("volume");

  // the mouse: buttons, then motion a unit a message
  for (int b : {4, 0, 2, 0, 1, 5, 0}) {
    top->mouse_strobe = 1; top->mouse_buttons = b; top->mouse_dx = 0; top->mouse_dy = 0;
    tick();
    model.mouse_buttons(b & 4, b & 2, b & 1);
    settle();
  }
  check("mouse buttons");
  const int moves[][2] = {{3, 0}, {-2, 0}, {0, 4}, {0, -1}, {2, -3}};
  for (auto& mv : moves) {
    top->mouse_strobe = 1; top->mouse_buttons = 0; top->mouse_dx = mv[0] & 0x3FF; top->mouse_dy = mv[1] & 0x3FF;
    tick();
    model.mouse_move(mv[0], mv[1]);
    settle();
  }
  check("mouse motion");

  printf("console: %d failures (%llu cycles)\n", failures, (unsigned long long)ticks);
  return failures ? 1 : 0;
}
