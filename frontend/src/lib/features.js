/** Build-time feature switches (Vite env). Email features stay hidden unless VITE_EMAIL_FEATURES=on. */
export const EMAIL_FEATURES = import.meta.env.VITE_EMAIL_FEATURES === "on";

/** Show a "server is waking up" note when a first load takes longer than this. */
export const SLOW_LOAD_MS = 4000;
