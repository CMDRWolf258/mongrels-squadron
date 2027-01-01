// Last independently verified official release metadata.
// Build 331 alone is the exact reviewed HUD return-to-service fallback.
// A reachable invalid/held live index NEVER falls back to these values;
// remove this fallback if a subsequent security incident affects it.
export const LAST_VERIFIED_RELEASES = {
  "scout": {
    "sequence": 505,
    "commit": "a4de18e19eaf3a66fb3fccda904a34897a421943",
    "tag": "mongrel-scout-rc-a4de18e19eaf",
    "publishedAt": "2026-12-31T16:45:57Z",
    "download": "https://github.com/CMDRWolf258/mongrels-squadron/releases/download/mongrel-scout-rc-a4de18e19eaf/MongrelScout-Candidate-Windows.zip",
    "supporting": "https://github.com/CMDRWolf258/mongrels-squadron/releases/download/mongrel-scout-rc-a4de18e19eaf/MongrelScout-Candidate-Windows.zip.sha256",
    "release": "https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-a4de18e19eaf",
    "sha256": "86e377b07b0b2a848c22f9730657e38c8c7fd0529fd2a7f42d24b017710a0874",
    "size": 38335865
  },
  "hud": {
    "sequence": 331,
    "commit": "cb8f91a5517959d04647269b02ce5280ec2db0fb",
    "tag": "mongrel-hud-advanced-cb8f91a55179",
    "verifiedAt": "2027-01-01T00:44:03Z",
    "download": "https://github.com/CMDRWolf258/mongrels-squadron/releases/download/mongrel-hud-advanced-cb8f91a55179/MongrelHUDAdvancedSetup.exe",
    "supporting": "https://github.com/CMDRWolf258/mongrels-squadron/releases/download/mongrel-hud-advanced-cb8f91a55179/MongrelHUDAdvanced-ThirdPartyNotices.zip",
    "release": "https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-cb8f91a55179",
    "sha256": "b9f32f504d40018447e8e846ee94b1ba706382dee0b6fe9a12f4fe9f8236562d",
    "size": 12820280
  }
};
