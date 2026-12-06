export type Locale = "arabizi" | "ar";

// Every string is [Arabizi, Arabic script] in everyday Tunisian. Same conventions as the backend phrases:
// 3 = ع, 7 = ح, 9 = ق, kh = خ. Borrowed French words people really say (solde, facture, wallet, pub) stay.
const S = {
  hello: ["Aslema", "عسلامة"],
  whoAreYou: ["Chkoun enti? Ikhtar el profil.", "شكون إنتي؟ اختار البروفيل."],
  newWallet: ["Wallet jdid", "Wallet جديد"],
  name: ["El esm", "الاسم"],
  phone: ["Nemra (8 arqam)", "النمرة (8 أرقام)"],
  role: ["Chkoun enti", "شكون إنتي"],
  guardianPhone: ["Nemret el wali (kan 3omrek a9all men 18)", "نمرة الولي (كان عمرك أقل من 18)"],
  create: ["3mel", "اعمل"],
  cancel: ["Annuli", "ألغي"],
  confirm: ["Confirmi", "أكّد"],
  close: ["Sakkar", "سكّر"],
  home: ["Dar", "الدار"],
  activity: ["7arakat", "الحركات"],
  score: ["Score", "السكور"],
  more: ["Akther", "أكثر"],
  ask: ["Okteb l Silbankeji…", "اكتب لسلبنكجي…"],
  listening: ["Nsama3… e7ki", "نسمع… احكي"],
  send: ["Ab3ath", "ابعث"],
  payQr: ["Khalles QR", "خلّص QR"],
  bills: ["Factures", "فاتورة"],
  recharge: ["Recharge", "شارجي"],
  save: ["Twaffer", "وفّر"],
  credit: ["Salaf", "سلف"],
  balance: ["Solde", "السولد"],
  recent: ["Akher el 7arakat", "آخر الحركات"],
  nothingYet: ["Mazel ma famma chay. Goulli chnowa t7eb ta3mel.", "مازال ما فمّا شي. قولّي شنوّة تحب تعمل."],
  prototype: ["Prototype, flous mouch 7a9i9iyin", "نموذج، فلوس موش حقيقيين"],
  practice: ["Tajriba", "تجربة"],
  practiceOn: ["Flous tajriba (mouch 7a9i9iyin)", "فلوس تجربة (موش حقيقيين)"],
  waiting: ["Yestanna fik", "يستنّى فيك"],
  pin: ["PIN (demo: 1234)", "PIN (ديمو: 1234)"],
  ack: ["Fhemt el khatar w n7eb nkammel", "فهمت الخطر ونحب نكمّل"],
  fee: ["3omoula", "العمولة"],
  total: ["El koll", "الكل"],
  after: ["Solde ba3d", "السولد بعد"],
  language: ["El logha", "اللغة"],
  nudges: ["Tfakkir", "تفكير"],
  nudgesHint: ["Tanbih men el arnaque dima mawjoud", "التنبيه من النصب ديما موجود"],
  switchPersona: ["Beddel el profil", "بدّل البروفيل"],
  hood: ["Ta7t el capot", "تحت الكابو"],
  learn: ["Net3allem", "نتعلّم"],
  shop: ["7anouti", "حانوتي"],
  keychain: ["Mfta7 QR", "مفتاح QR"],
  settings: ["Paramètres", "الباراميتر"],
  demoTools: ["Outils demo", "أدوات الديمو"],
  boost: ["Zid jem3a khidma (demo)", "زيد جمعة خدمة (ديمو)"],
  reset: ["Rajja3 el demo", "رجّع الديمو"],
  quizTitle: ["Vrai wala arnaque?", "صحيح ولا نصب؟"],
  receipt: ["Wasl", "وصل"],
  month: ["El chhar hedha", "الشهر هذا"],
  in: ["Dkhal", "دخل"],
  out: ["Masrouf", "مصروف"],
  tip: ["Nasi7a", "نصيحة"],
  repay: ["Raja3 el salaf", "رجّع السلف"],
  block: ["Bloqi el mfta7", "بلوكي المفتاح"],
  createLink: ["3mel lien", "اعمل لين"],
  amount: ["El mablagh (DT)", "المبلغ (دينار)"],
  descr: ["Wasf", "وصف"],
  cashIn: ["Dakhkhel flous", "دخّل فلوس"],
  cashOut: ["Ekhrej flous", "اخرج فلوس"],
  customer: ["El 7arif", "الحريف"],
  find: ["Lawwej", "لوّج"],
  dashboards: ["Tableau", "اللوحة"],
  simulated: ["Simulé", "تجريبي"],
  openSlip: ["Wara9a lel ta2kid", "ورقة للتأكيد"],
  nothingPending: ["Ma famma chay yestanna", "ما فمّا شي يستنّى"],
  speak: ["E7ki", "احكي"],
  noMic: ["El micro mouch mawjoud fel navigateur. Okteb.", "المايكرو موش موجود في المتصفح. اكتب."],
  voiceUnsupported: ["El e7ki yekhdem fi Chrome, Edge wala Safari. Okteb wala jarreb navigateur okhra.", "الحكي يخدم في Chrome وEdge وSafari. اكتب ولا جرّب متصفح آخر."],
  voiceInsecure: ["El micro yekhdem ken fi localhost wala https. Iftah el app b 127.0.0.1.", "المايكرو يخدم كان في localhost ولا https. افتح الأب بـ 127.0.0.1."],
  voiceDenied: ["El micro mamnou3. 7ell el idhn mel cadenas fel navigateur w 3awed.", "المايكرو ممنوع. حلّ الإذن من القفل في المتصفح وعاود."],
  voiceNoMic: ["Ma l9ina micro. Wassal micro w 3awed.", "ما لقيناش مايكرو. وصّل مايكرو وعاود."],
  voiceNetwork: ["El e7ki fi Chrome yheb internet. Okteb wala 3awed ba3d.", "الحكي في Chrome يحب إنترنت. اكتب ولا عاود بعد."],
  voiceNoSpeech: ["Ma sma3tek chay. 3awed e7ki 9rib lel micro.", "ما سمعتكش. عاود احكي قريب للمايكرو."],
  voiceOther: ["Sar mochkel fel micro. 3awed wala okteb.", "صار مشكل في المايكرو. عاود ولا اكتب."],
  voiceNoVoice: ["Ma famma 7atta sawt 3arabi fel navigateur. Edge 3andou aswat 3arabiya jahza.", "ما فمّا حتى صوت عربي في المتصفح. Edge عندو أصوات عربية جاهزة."],
  speakOn: ["Sawt: nsama3 el jawab", "الصوت: نسمع الجواب"],
  speakOff: ["Sawt: mteffi", "الصوت: مطفي"],
  replay: ["Sma3 el jawab", "اسمع الجواب"],
  stopVoice: ["Wa99ef el sawt", "وقّف الصوت"],
  retry: ["3awed", "عاود"],
  offline: ["Mouch mconnecti. 3awed ba3d chwaya.", "موش متصل. عاود بعد شوية."],
  done: ["Mrigel", "مريڨل"],
  today: ["Lyoum", "اليوم"],
  yesterday: ["El bar7", "البارح"],
  earlier: ["9bal", "قبل"],
  creditProgress: ["El score mte3ek", "السكور متاعك"],
  creditUnlockAt: ["Salaf men {n}", "سلف من {n}"],
  thinking: ["Silbankeji y7eb…", "سلبنكجي يفكّر…"],
  toolWorking: ["Nchouf: {tool}", "نشوف: {tool}"],
  engine: ["Moteur de Silbankeji", "موتور سلبنكجي"],
  engineHint: ["Chkoun yfakkar: el 3a9l el local (LM Studio), Claude, wala el 9awa3id el mabniyin.", "شكون يفكّر: العقل المحلّي (LM Studio)، Claude، ولا القواعد المبنية."],
  engineRules: ["9awa3id", "القواعد"],
  engineLocal: ["LM Studio", "LM Studio"],
  engineClaude: ["Claude", "Claude"],
  engineAddress: ["3enwen el server", "عنوان السيرفر"],
  engineModel: ["El modèle", "الموديل"],
  engineAuto: ["Automatique (el awel mel 7ejm)", "أوتوماتيك (الأول من القايمة)"],
  engineTest: ["Jarreb el connexion", "جرّب الكونكسيون"],
  engineMode: ["Tari9et el khedma", "طريقة الخدمة"],
  engineModeLlm: ["El modèle yqoud, w el 9awa3id ye7miw el flous", "الموديل يقود، والقواعد يحميو الفلوس"],
  engineModeHybrid: ["El 9awa3id lawla (asra3), w el modèle lel baki", "القواعد الأوّل (أسرع)، والموديل للباقي"],
  engineSave: ["Sajjel", "سجّل"],
  engineSaved: ["Tsajjel", "تسجّل"],
  engineOk: ["Mconnecti", "متكونكتي"],
  engineTools: ["El outils", "الأدوات"],
  engineNative: ["natif ✓", "natif ✓"],
  engineText: ["b el ktiba ✓", "بالكتابة ✓"],
  engineNone: ["ma yestaamelhomch", "ما يستعملهمش"],
  engineGuide: [
    "LM Studio → tab Developer → 7ammel modèle (Qwen2.5 Instruct wala Llama 3.1) → Start Server.",
    "LM Studio ← تاب Developer ← حمّل موديل (Qwen2.5 Instruct ولا Llama 3.1) ← Start Server.",
  ],
  via: ["bel", "بـ"],
} as const;

export type Key = keyof typeof S;

export function tr(key: Key, locale: Locale, values?: Record<string, string | number>): string {
  let text: string = S[key][locale === "ar" ? 1 : 0];
  if (values) for (const [k, v] of Object.entries(values)) text = text.replace(`{${k}}`, String(v));
  return text;
}

export const ROLE_BLURB: Record<string, [string, string]> = {
  artisan: ["7arfia, Sidi Bouzid", "حرفية، سيدي بوزيد"],
  parent: ["Wali", "ولي"],
  student: ["Telmidha (9asra)", "تلميذة (قاصرة)"],
  elder: ["Kbir b mfta7", "كبير بمفتاح"],
  cash_agent: ["Wakil (cash)", "وكيل (كاش)"],
  advertiser: ["Mo3lin / mosta3mer", "معلن / مستثمر"],
  ops: ["Kashy ops", "عمليات كاشي"],
};

/** Dinars with millimes only when there are some: 20 DT, 20,5 DT, 215,7 DT, 1 250 DT. Same as the backend. */
export function dt(millimes: number): string {
  const value = Math.trunc(millimes);
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);
  const dinars = Math.trunc(abs / 1000);
  const mills = abs % 1000;
  const whole = new Intl.NumberFormat("fr-TN").format(dinars).replace(/[  ]/g, " ");
  if (mills === 0) return `${sign}${whole} DT`;
  return `${sign}${whole},${String(mills).padStart(3, "0").replace(/0+$/, "")} DT`;
}
