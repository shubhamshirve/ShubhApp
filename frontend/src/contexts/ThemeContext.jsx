import { createContext, useContext, useState, useEffect } from "react";

// E-Bill Theme Definitions
export const themes = {
  modern: {
    name: "Modern",
    description: "Teal Navy UI theme (Default)",
    primary: "#0a4d7a",      // Primary Default
    primaryHover: "#0d65a0", // Primary Hover
    primaryPressed: "#073554", // Primary Pressed
    subtleTint: "#e6f0f7",   // Primary Subtle Tint
    secondary: "#10B981",    // Emerald-500
    accent: "#0d65a0",       // Primary Hover
    sidebar: "#FFFFFF",      // Card Surface
    sidebarHover: "#e6f0f7", // Primary Subtle Tint
    headerBg: "#FFFFFF",
    pageBg: "#f8fafc",       // Page Background
    cardBg: "#FFFFFF",       // Card Surface
    textPrimary: "#0f172a",  // Primary Text
    textSecondary: "#475569", // Secondary Text
    border: "#e2e8f0",       // Border / Divider
  },
  classic: {
    name: "Classic",
    description: "E-Bill brand colors",
    primary: "#0066B2",      // EB Blue
    primaryHover: "#004080", // EB Deep Blue
    secondary: "#44AB62",    // EB Green
    accent: "#004080",       // EB Deep Blue
    sidebar: "#004080",      // EB Deep Blue
    sidebarHover: "#0066B2", // EB Blue
    headerBg: "#FFFFFF",
    pageBg: "#EFEFEF",       // Cool Gray
    cardBg: "#FFFFFF",
    textPrimary: "#004080",  // EB Deep Blue
    textSecondary: "#64748B",
    border: "#CBD5E1",
  }
};

const ThemeContext = createContext({
  theme: "modern",
  themeConfig: themes.modern,
  setTheme: () => {},
  loading: true,
});

export const useTheme = () => useContext(ThemeContext);

export const ThemeProvider = ({ children, authAxios, user }) => {
  const [theme, setThemeState] = useState("modern");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchTheme = async () => {
      if (!user || user.role === "admin") {
        // Admin uses modern theme by default
        setThemeState("modern");
        setLoading(false);
        return;
      }
      
      try {
        const res = await authAxios.get("/operator/theme-settings");
        setThemeState(res.data.theme || "modern");
      } catch (err) {
        // Default to modern for new users
        setThemeState("modern");
      } finally {
        setLoading(false);
      }
    };

    if (authAxios && user) {
      fetchTheme();
    } else {
      setLoading(false);
    }
  }, [authAxios, user]);

  const setTheme = async (newTheme) => {
    if (newTheme === theme) return;
    
    try {
      if (authAxios && user && user.role !== "admin") {
        await authAxios.put(`/operator/theme-settings?theme=${newTheme}`);
      }
      setThemeState(newTheme);
    } catch (err) {
      console.error("Failed to save theme:", err);
    }
  };

  const themeConfig = themes[theme] || themes.modern;

  return (
    <ThemeContext.Provider value={{ theme, themeConfig, setTheme, loading }}>
      {children}
    </ThemeContext.Provider>
  );
};

export default ThemeContext;
