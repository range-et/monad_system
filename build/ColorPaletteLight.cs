// GENERATED — DO NOT EDIT
// Source: monad_system/colors.json via src/templates/c_sharp_template.py
using UnityEngine;

namespace Monad
{
    public static class ColorPaletteLight
    {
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
        static ColorPaletteLight()
        {
            // Ground, ink, and rules
            Background = ColorFromHex("#F4F2EC");
            PrimaryText = ColorFromHex("#121210");
            SecondaryText = ColorFromHex("#5A5A56");
            Disabled = ColorFromHex("#706E68");
            Border = ColorFromHex("#B8B4A8");
            BorderSubtle = ColorFromHex("#D8D4C9");

            // Layered backgrounds
            Layer_01 = ColorFromHex("#FAF9F5");
            Layer_02 = ColorFromHex("#EAE7DF");
            Layer_03 = ColorFromHex("#DDD9CE");

            // Canonical agnostic signals
            Information = ColorFromHex("#3586E8");
            Warning = ColorFromHex("#E0A419");
            Highlight = ColorFromHex("#E0A419");
            Start = ColorFromHex("#2FA35E");
            End = ColorFromHex("#9B6BE0");
            Alert = ColorFromHex("#E4002B");

            // Opacity steps
            LowOpacity = 0.2f;
            HighOpacity = 0.8f;
        }

        // Create RGB color from 0-255 values
        private static Color ColorFromRGB(int r, int g, int b)
        {
            r = Mathf.Clamp(r, 0, 255);
            g = Mathf.Clamp(g, 0, 255);
            b = Mathf.Clamp(b, 0, 255);

            return new Color(r / 255f, g / 255f, b / 255f);
        }

        // Convert a hex color code to a Color object
        public static Color ColorFromHex(string hexCode)
        {
            if (hexCode.StartsWith("#"))
            {
                hexCode = hexCode.Substring(1);
            }

            if (hexCode.Length != 6)
            {
                throw new System.ArgumentException("Invalid hex color code. Use 6 hex digits.");
            }

            float r = int.Parse(hexCode.Substring(0, 2), System.Globalization.NumberStyles.HexNumber) / 255f;
            float g = int.Parse(hexCode.Substring(2, 2), System.Globalization.NumberStyles.HexNumber) / 255f;
            float b = int.Parse(hexCode.Substring(4, 2), System.Globalization.NumberStyles.HexNumber) / 255f;

            return new Color(r, g, b, 1f);
        }
    }
}
