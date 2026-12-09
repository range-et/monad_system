// MonadPalette.h
// Generated from colors.json — do not edit directly.
// Monad Design System — header-only C++ palette for Arduino, ESP32,
// e-ink, OLED, TFT, and other embedded displays.
//
// Source of truth is 24-bit RGB888 (uint32_t, 0x00RRGGBB). Use the
// constexpr helpers rgb565(), gray8(), mono() to downsample for the
// display you are targeting — the compiler folds them to literals.

#pragma once

#include <stdint.h>

namespace monad {

// ── Format conversion helpers ──────────────────────────────────────────
// RGB888 source colors are packed as 0x00RRGGBB in a uint32_t.

constexpr uint8_t r8(uint32_t c) { return (uint8_t)((c >> 16) & 0xFF); }
constexpr uint8_t g8(uint32_t c) { return (uint8_t)((c >>  8) & 0xFF); }
constexpr uint8_t b8(uint32_t c) { return (uint8_t)( c        & 0xFF); }

// RGB565 — colour TFTs and most colour e-ink drivers
// (Adafruit GFX, TFT_eSPI, LVGL, GxEPD2 colour modes).
constexpr uint16_t rgb565(uint32_t c) {
    return (uint16_t)(((r8(c) & 0xF8) << 8)
                    | ((g8(c) & 0xFC) << 3)
                    |  (b8(c) >> 3));
}

// 8-bit grayscale using Rec. 601 luma. Integer-only, AVR-safe.
constexpr uint8_t gray8(uint32_t c) {
    return (uint8_t)((r8(c) * 77 + g8(c) * 150 + b8(c) * 29) >> 8);
}

// 1-bit monochrome — for SSD1306 OLEDs and B&W e-ink
// (Waveshare, GxEPD2). Returns true when the colour is closer to
// white than black (the standard 1-bit imaging convention). For
// e-ink panels where 'true == ink on paper' you typically want the
// inverted form: bool ink = !mono(token);
constexpr bool mono(uint32_t c, uint8_t threshold = 128) {
    return gray8(c) >= threshold;
}

// ── Dark theme (default) ───────────────────────────────────────────────
namespace dark {
    constexpr uint32_t BACKGROUND        = 0x0D0D0C;
    constexpr uint32_t LAYER_01          = 0x151514;
    constexpr uint32_t LAYER_02          = 0x1E1E1C;
    constexpr uint32_t LAYER_03          = 0x282825;
    constexpr uint32_t TEXT_PRIMARY      = 0xF2F0E8;
    constexpr uint32_t TEXT_SECONDARY    = 0xA6A49D;
    constexpr uint32_t TEXT_DISABLED     = 0x817F78;
    constexpr uint32_t BORDER            = 0x383734;
    constexpr uint32_t BORDER_SUBTLE     = 0x242421;

    // Shared semantic tokens
    constexpr uint32_t INFORMATION       = 0x3586E8;
    constexpr uint32_t WARNING           = 0xE0A419;
    constexpr uint32_t START             = 0x2FA35E;
    constexpr uint32_t END               = 0x9B6BE0;
    constexpr uint32_t ALERT             = 0xE4002B;
    constexpr uint32_t INTERACTIVE       = 0x3586E8;
    constexpr uint32_t SUPPORT_INFO      = 0x3586E8;
    constexpr uint32_t SUPPORT_SUCCESS   = 0x2FA35E;
    constexpr uint32_t SUPPORT_WARNING   = 0xE0A419;
    constexpr uint32_t SUPPORT_ERROR     = 0xE4002B;
    constexpr uint32_t HIGHLIGHT         = 0xE0A419;
    constexpr uint32_t DISABLED          = 0x817F78;
}  // namespace dark

// ── Light theme ────────────────────────────────────────────────────────
namespace light {
    constexpr uint32_t BACKGROUND        = 0xF4F2EC;
    constexpr uint32_t LAYER_01          = 0xFAF9F5;
    constexpr uint32_t LAYER_02          = 0xEAE7DF;
    constexpr uint32_t LAYER_03          = 0xDDD9CE;
    constexpr uint32_t TEXT_PRIMARY      = 0x121210;
    constexpr uint32_t TEXT_SECONDARY    = 0x5A5A56;
    constexpr uint32_t TEXT_DISABLED     = 0x706E68;
    constexpr uint32_t BORDER            = 0xB8B4A8;
    constexpr uint32_t BORDER_SUBTLE     = 0xD8D4C9;

    // Shared semantic tokens
    constexpr uint32_t INFORMATION       = 0x3586E8;
    constexpr uint32_t WARNING           = 0xE0A419;
    constexpr uint32_t START             = 0x2FA35E;
    constexpr uint32_t END               = 0x9B6BE0;
    constexpr uint32_t ALERT             = 0xE4002B;
    constexpr uint32_t INTERACTIVE       = 0x3586E8;
    constexpr uint32_t SUPPORT_INFO      = 0x3586E8;
    constexpr uint32_t SUPPORT_SUCCESS   = 0x2FA35E;
    constexpr uint32_t SUPPORT_WARNING   = 0xE0A419;
    constexpr uint32_t SUPPORT_ERROR     = 0xE4002B;
    constexpr uint32_t HIGHLIGHT         = 0xE0A419;
    constexpr uint32_t DISABLED          = 0x817F78;
}  // namespace light

// ── Active theme alias ─────────────────────────────────────────────────
// Dark is the default. Define MONAD_LIGHT_THEME before including to flip.
#ifdef MONAD_LIGHT_THEME
namespace theme = light;
#else
namespace theme = dark;
#endif

}  // namespace monad
