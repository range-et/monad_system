// MonadStrata.swift
// Generated from colors.json — do not edit directly.
// Strata tokens mirror build/monad.css (--strata-*).

import SwiftUI

#if canImport(UIKit)
import UIKit
#endif
#if canImport(AppKit)
import AppKit
#endif

public enum MonadStrata {

    // MARK: - Ground / type / structure (light / dark)

    public static let bg = _adaptive(
        light: "#F4F2EC",
        dark: "#0D0D0C"
    )
    public static let layer01 = _adaptive(
        light: "#FAF9F5",
        dark: "#151514"
    )
    public static let layer02 = _adaptive(
        light: "#EAE7DF",
        dark: "#1E1E1C"
    )
    public static let layer03 = _adaptive(
        light: "#DDD9CE",
        dark: "#282825"
    )

    public static let textPrimary = _adaptive(
        light: "#121210",
        dark: "#F2F0E8"
    )
    public static let textSecondary = _adaptive(
        light: "#5A5A56",
        dark: "#A6A49D"
    )
    public static let textDisabled = _adaptive(
        light: "#706E68",
        dark: "#817F78"
    )

    public static let border = _adaptive(
        light: "#B8B4A8",
        dark: "#383734"
    )
    public static let borderSubtle = _adaptive(
        light: "#D8D4C9",
        dark: "#242421"
    )

    public static var overlay: Color {
        #if os(macOS)
        Color(nsColor: NSColor(name: nil, dynamicProvider: { appearance in
            let dark = appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
            return NSColor.black.withAlphaComponent(dark ? 0.72 : 0.32)
        })!)
        #else
        Color(uiColor: UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor.black.withAlphaComponent(0.72)
                : UIColor.black.withAlphaComponent(0.32)
        })
        #endif
    }

    // MARK: - Signal (shared + hover states)

    public static let interactive = Color(hex: "#3586E8")
    public static let interactiveHover = Color(hex: "#2D71C5")
    public static let interactiveActive = Color(hex: "#2764AE")

    // MARK: - Canonical signals

    public static let info = Color(hex: "#3586E8")
    public static let warning = Color(hex: "#E0A419")
    public static let highlight = Color(hex: "#E0A419")
    public static let start = Color(hex: "#2FA35E")
    public static let success = Color(hex: "#2FA35E")
    public static let end = Color(hex: "#9B6BE0")
    public static let error = Color(hex: "#E4002B")
    public static let onError = Color(hex: "#FAF9F5")
    public static let disabled = Color(hex: "#817F78")

    // MARK: - Contrast-verified adaptive signal inks (WCAG AA >= 4.5:1)

    public static let interactiveText = _adaptive(
        light: "#0047AB",
        dark: "#3586E8"
    )
    public static let infoText = _adaptive(
        light: "#0047AB",
        dark: "#3586E8"
    )
    public static let warningText = _adaptive(
        light: "#855600",
        dark: "#E0A419"
    )
    public static let startText = _adaptive(
        light: "#1A6B37",
        dark: "#2FA35E"
    )
    public static let successText = _adaptive(
        light: "#1A6B37",
        dark: "#2FA35E"
    )
    public static let endText = _adaptive(
        light: "#5E2D9C",
        dark: "#9B6BE0"
    )
    public static let errorText = _adaptive(
        light: "#C40024",
        dark: "#FF5263"
    )

    // MARK: - Adaptive helper

    fileprivate static func _adaptive(light: String, dark: String) -> Color {
        #if os(macOS)
        Color(nsColor: NSColor(name: nil, dynamicProvider: { appearance in
            let isDark = appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
            return NSColor(hex: isDark ? dark : light)
        })!)
        #else
        Color(uiColor: UIColor { traits in
            UIColor(hex: traits.userInterfaceStyle == .dark ? dark : light)
        })
        #endif
    }
}

// MARK: - Hex parsing

extension Color {
    init(hex: String) {
        let cleaned = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        var int: UInt64 = 0
        Scanner(string: cleaned).scanHexInt64(&int)
        let a, r, g, b: UInt64
        switch cleaned.count {
        case 6:
            (a, r, g, b) = (255, int >> 16, int >> 8 & 0xFF, int & 0xFF)
        case 8:
            (a, r, g, b) = (int >> 24, int >> 16 & 0xFF, int >> 8 & 0xFF, int & 0xFF)
        default:
            (a, r, g, b) = (255, 0, 0, 0)
        }
        self.init(
            .sRGB,
            red: Double(r) / 255,
            green: Double(g) / 255,
            blue: Double(b) / 255,
            opacity: Double(a) / 255
        )
    }
}

#if canImport(UIKit)
extension UIColor {
    convenience init(hex: String) {
        let cleaned = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        var int: UInt64 = 0
        Scanner(string: cleaned).scanHexInt64(&int)
        let a, r, g, b: UInt64
        switch cleaned.count {
        case 6:
            (a, r, g, b) = (255, int >> 16, int >> 8 & 0xFF, int & 0xFF)
        case 8:
            (a, r, g, b) = (int >> 24, int >> 16 & 0xFF, int >> 8 & 0xFF, int & 0xFF)
        default:
            (a, r, g, b) = (255, 0, 0, 0)
        }
        self.init(red: CGFloat(r) / 255, green: CGFloat(g) / 255, blue: CGFloat(b) / 255, alpha: CGFloat(a) / 255)
    }
}
#endif

#if canImport(AppKit)
extension NSColor {
    convenience init(hex: String) {
        let cleaned = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        var int: UInt64 = 0
        Scanner(string: cleaned).scanHexInt64(&int)
        let a, r, g, b: UInt64
        switch cleaned.count {
        case 6:
            (a, r, g, b) = (255, int >> 16, int >> 8 & 0xFF, int & 0xFF)
        case 8:
            (a, r, g, b) = (int >> 24, int >> 16 & 0xFF, int >> 8 & 0xFF, int & 0xFF)
        default:
            (a, r, g, b) = (255, 0, 0, 0)
        }
        self.init(
            red: CGFloat(r) / 255,
            green: CGFloat(g) / 255,
            blue: CGFloat(b) / 255,
            alpha: CGFloat(a) / 255
        )
    }
}
#endif
