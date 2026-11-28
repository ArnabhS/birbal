// UI strings per Tier 1 language. Main actions carry a small English line too,
// because judges read English. Tier 2/3 languages fall back to English UI.

// `locale` is for browser speech and voices; `wispr` is the ISO 639-1 list sent
// to Wispr Flow (always explicit: it can't tell Hinglish or Bengali apart by ear).
// Wispr's docs don't list a Hinglish code; we restrict it to Hindi + English.
export const LANGUAGES = [
  { code: "hi-Latn", label: "Hinglish", locale: "hi-IN", wispr: ["hi", "en"], tier: 1 },
  { code: "hi", label: "हिन्दी", locale: "hi-IN", wispr: ["hi"], tier: 1 },
  { code: "en", label: "English", locale: "en-IN", wispr: ["en"], tier: 1 },
  { code: "bn", label: "বাংলা", locale: "bn-IN", wispr: ["bn"], tier: 1 },
  { code: "ta", label: "தமிழ்", locale: "ta-IN", wispr: ["ta"], tier: 2 },
  { code: "te", label: "తెలుగు", locale: "te-IN", wispr: ["te"], tier: 2 },
  { code: "mr", label: "मराठी", locale: "mr-IN", wispr: ["mr"], tier: 2 },
  { code: "gu", label: "ગુજરાતી", locale: "gu-IN", wispr: ["gu"], tier: 2 },
  { code: "kn", label: "ಕನ್ನಡ", locale: "kn-IN", wispr: ["kn"], tier: 2 },
  { code: "ml", label: "മലയാളം", locale: "ml-IN", wispr: ["ml"], tier: 2 },
  { code: "pa", label: "ਪੰਜਾਬੀ", locale: "pa-IN", wispr: ["pa"], tier: 2 },
  { code: "ur", label: "اردو", locale: "ur-IN", wispr: ["ur"], tier: 2 },
];

const EN = {
  tagline: "Your voice coach for loan deals",
  start: "Start listening",
  stop: "Stop listening",
  idleHint: "Press when the deal starts",
  listeningHint: "Listening…",
  speechBrowser: "Speech: browser",
  speechWispr: "Speech: Wispr Flow",
  wisprNotSet: "Wispr Flow key not set: using browser speech",
  wisprFailed: "Wispr Flow unavailable: using browser speech",
  aiNotSet: "AI key not set: offline rules",
  aiOn: "AI: on",
  liveCoach: "Live coach",
  myDeals: "My deals",
  tryDemo: "Try a demo",
  typeLine: "Type a line instead",
  typePlaceholder: "e.g. Bees hazaar le lo, teen rupaye sainkda",
  send: "Send",
  newDeal: "New deal",
  close: "Close",
  theirRate: "Their rate",
  bankRate: "Bank (Kisan Credit Card)",
  sayBack: "Say back",
  askLender: "Ask the lender",
  heard: "Heard",
  noDeals: "No saved deals yet.",
  noDealsHint: "Deals you save with a spoken receipt show up here.",
  micBlocked: "The microphone is blocked. Click the lock icon in the address bar, allow the microphone, then press start again. Or use Try a demo.",
  noSpeech: "This browser can't listen. Use Chrome, or use Try a demo.",
  needsKey: "This language needs an AI key. Switch to Hinglish, Hindi, English or Bengali.",
  switchLanguage: "Switch language",
  latency: "whisper time",
  mute: "Mute whispers",
  unmute: "Speak whispers",
  connecting: "Connecting…",
  offline: "Connection lost. Reconnecting…",
};

const STRINGS = {
  "hi-Latn": {
    tagline: "Loan deal ke liye aapka kaan mein salahkaar",
    start: "Sunna shuru karein",
    stop: "Sunna band karein",
    idleHint: "Deal shuru ho to dabaiye",
    listeningHint: "Sun raha hoon…",
    liveCoach: "Live coach",
    myDeals: "Meri deals",
    tryDemo: "Demo chalaiye",
    typeLine: "Bolne ki jagah likhiye",
    send: "Bhejo",
    newDeal: "Nayi deal",
    theirRate: "Unka rate",
    bankRate: "Bank (Kisan Credit Card)",
    sayBack: "Bolo",
    askLender: "Poochho",
    heard: "Suna",
    noDeals: "Abhi koi deal save nahi hai.",
    needsKey: "Is bhasha ke liye AI key chahiye. Hinglish, Hindi, English ya Bangla chuniye.",
    switchLanguage: "Bhasha badlein",
  },
  hi: {
    tagline: "लोन डील के लिए आपका कान में सलाहकार",
    start: "सुनना शुरू करें",
    stop: "सुनना बंद करें",
    idleHint: "डील शुरू हो तो दबाइए",
    listeningHint: "सुन रहा हूँ…",
    liveCoach: "लाइव कोच",
    myDeals: "मेरी डील",
    tryDemo: "डेमो चलाइए",
    typeLine: "बोलने की जगह लिखिए",
    send: "भेजो",
    newDeal: "नई डील",
    theirRate: "उनका रेट",
    bankRate: "बैंक (किसान क्रेडिट कार्ड)",
    sayBack: "बोलो",
    askLender: "पूछो",
    heard: "सुना",
    noDeals: "अभी कोई डील सेव नहीं है।",
    needsKey: "इस भाषा के लिए AI key चाहिए। हिंदी, Hinglish, English या বাংলা चुनिए।",
    switchLanguage: "भाषा बदलें",
  },
  en: {},
  bn: {
    tagline: "ঋণের কথাবার্তায় আপনার কানে-কানে পরামর্শদাতা",
    start: "শোনা শুরু করুন",
    stop: "শোনা বন্ধ করুন",
    idleHint: "কথা শুরু হলে চাপুন",
    listeningHint: "শুনছি…",
    liveCoach: "লাইভ কোচ",
    myDeals: "আমার ডিল",
    tryDemo: "ডেমো চালান",
    typeLine: "বলার বদলে লিখুন",
    send: "পাঠান",
    newDeal: "নতুন ডিল",
    theirRate: "ওদের রেট",
    bankRate: "ব্যাংক (কিষাণ ক্রেডিট কার্ড)",
    sayBack: "বলুন",
    askLender: "জিজ্ঞেস করুন",
    heard: "শুনলাম",
    noDeals: "এখনও কোনো ডিল সেভ হয়নি।",
    needsKey: "এই ভাষার জন্য AI key লাগবে। বাংলা, হিন্দি, Hinglish বা English বেছে নিন।",
    switchLanguage: "ভাষা বদলান",
  },
};

export function t(lang, key) {
  const table = STRINGS[lang] || {};
  return table[key] ?? EN[key] ?? key;
}

// English sub-line for main actions, shown only when the UI is not English.
export function en(lang, key) {
  return lang === "en" || !STRINGS[lang] ? "" : EN[key] ?? "";
}

export function languageInfo(code) {
  return LANGUAGES.find((l) => l.code === code) || LANGUAGES[0];
}
