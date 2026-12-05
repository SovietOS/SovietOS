/* Optional native helper for FakeOS telemetry. Python falls back if not built. */
int sos_cpu(long ms) { return 14 + (int)((ms * 17 / 10000) % 24); }
int sos_mem(long ms) { return 41 + (int)((ms / 2000) % 14); }
