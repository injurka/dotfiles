// BEGIN Zen low-memory tab unloading
// Only consider tabs inactive for 30 minutes when available memory runs low.
user_pref("browser.tabs.unloadOnLowMemory", true);
user_pref("browser.tabs.min_inactive_duration_before_unload", 1800000);
user_pref("browser.low_commit_space_threshold_percent", 15);
// END Zen low-memory tab unloading
