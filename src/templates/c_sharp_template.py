def create_csharp_template(
    background_color="#0D0D0C",
    primary_text_color="#F2F0E8",
    secondary_text_color="#A6A49D",
    disabled_color="#817F78",
    border_color="#383734",
    border_subtle_color="#242421",
    layer01_color="#151514",
    layer02_color="#1E1E1C",
    layer03_color="#282825",
    information_color="#3586E8",
    warning_color="#E0A419",
    highlight_color="#E0A419",
    start_color="#2FA35E",
    end_color="#9B6BE0",
    alert_color="#E4002B",
    class_name="ColorPalette",
):
    template = f"""// GENERATED — DO NOT EDIT
// Source: monad_system/colors.json via src/templates/c_sharp_template.py
using UnityEngine;

namespace Monad
{{
    public static class {class_name}
    {{
        // Ground, ink, and rules
        public static readonly Color Background;
        public static readonly Color PrimaryText;
        public static readonly Color SecondaryText;
        public static readonly Color Disabled;
        public static readonly Color Border;
        public static readonly Color BorderSubtle;

        // Layered backgrounds (depth tiers — see colors.json General_UI_Colors)
        public static readonly Color Layer_01;
        public static readonly Color Layer_02;
        public static readonly Color Layer_03;

        // Canonical agnostic signals
        public static readonly Color Information;
        public static readonly Color Warning;
        public static readonly Color Highlight;
        public static readonly Color Start;
        public static readonly Color End;
        public static readonly Color Alert;

        // Opacity steps
        public static readonly float LowOpacity;
        public static readonly float HighOpacity;

        // Static constructor to initialize colors
        static {class_name}()
        {{
            // Ground, ink, and rules
            Background = ColorFromHex("{background_color}");
            PrimaryText = ColorFromHex("{primary_text_color}");
            SecondaryText = ColorFromHex("{secondary_text_color}");
            Disabled = ColorFromHex("{disabled_color}");
            Border = ColorFromHex("{border_color}");
            BorderSubtle = ColorFromHex("{border_subtle_color}");

            // Layered backgrounds
            Layer_01 = ColorFromHex("{layer01_color}");
            Layer_02 = ColorFromHex("{layer02_color}");
            Layer_03 = ColorFromHex("{layer03_color}");

            // Canonical agnostic signals
            Information = ColorFromHex("{information_color}");
            Warning = ColorFromHex("{warning_color}");
            Highlight = ColorFromHex("{highlight_color}");
            Start = ColorFromHex("{start_color}");
            End = ColorFromHex("{end_color}");
            Alert = ColorFromHex("{alert_color}");

            // Opacity steps
            LowOpacity = 0.2f;
            HighOpacity = 0.8f;
        }}

        // Create RGB color from 0-255 values
        private static Color ColorFromRGB(int r, int g, int b)
        {{
            r = Mathf.Clamp(r, 0, 255);
            g = Mathf.Clamp(g, 0, 255);
            b = Mathf.Clamp(b, 0, 255);

            return new Color(r / 255f, g / 255f, b / 255f);
        }}

        // Convert a hex color code to a Color object
        public static Color ColorFromHex(string hexCode)
        {{
            if (hexCode.StartsWith("#"))
            {{
                hexCode = hexCode.Substring(1);
            }}

            if (hexCode.Length != 6)
            {{
                throw new System.ArgumentException("Invalid hex color code. Use 6 hex digits.");
            }}

            float r = int.Parse(hexCode.Substring(0, 2), System.Globalization.NumberStyles.HexNumber) / 255f;
            float g = int.Parse(hexCode.Substring(2, 2), System.Globalization.NumberStyles.HexNumber) / 255f;
            float b = int.Parse(hexCode.Substring(4, 2), System.Globalization.NumberStyles.HexNumber) / 255f;

            return new Color(r, g, b, 1f);
        }}
    }}
}}
"""
    return template
