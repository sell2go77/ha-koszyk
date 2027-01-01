/*
 * Koszyk: a shopping list card for Home Assistant (custom:koszyk-card).
 * Vanilla JS, Web Component, no dependencies and no build step.
 *
 * Implementation rules:
 *  - The DOM is built once; `set hass` only stores the object (no rendering on every Home Assistant state change).
 *  - The list is updated by key: rows are reused by item id, so a snapshot from the server
 *    does not replace the element under the user's finger.
 *  - One delegated listener on the list; optimistic toggle (the UI changes at once).
 *  - User data only through textContent / DOM nodes (never innerHTML).
 */

const CARD_VERSION = "1.6.1";

const STRINGS_PL = {
  addPlaceholder: "Dodaj produkt",
  paste: "Wklej",
  tabTodo: "Do kupienia",
  tabBought: "Kupione",
  tabStock: "Zapasy",
  more: "Więcej",
  cart: "koszyk",
  ofTotal: "z",
  withPrice: "z ceną",
  done: "Gotowe",
  emptyTodoButton: "Wklej listę od domowników",
  emptyTodoHint: "albo dodaj produkt na dole",
  emptyBought: "Nic jeszcze nie kupiono",
  total: "Razem",
  finish: "Zakończ zakupy",
  undo: "Cofnij",
  boughtToast: "Kupione",
  unboughtToast: "Przywrócono",
  removedToast: "Usunięto",
  alreadyOnList: "Już na liście",
  alreadyInCart: "Już w koszyku",
  addAnyway: "Dodaj mimo to",
  qtyIncreased: "Zwiększono ilość",
  addedN: (n) => `Dodano ${n} ${plural(n, "produkt", "produkty", "produktów")}`,
  finishedToast: "Zakupy zapisane",
  importTitle: "Wklej listę",
  importPlaceholder: "Wklej tu wiadomość z listą zakupów…",
  split: "Rozdziel",
  modeAi: "✨ Tryb AI",
  modeLocal: "Tryb lokalny",
  recognized: (n) => `Rozpoznano ${n} ${plural(n, "pozycję", "pozycje", "pozycji")}`,
  addN: (n) => `Dodaj ${n}`,
  pasteAtLeastOne: "Wklej co najmniej jeden produkt",
  aiFallback: "AI niedostępne — użyto trybu lokalnego",
  fromWhom: "Od kogo",
  nobody: "—",
  onList: "już na liście",
  inCart: "w koszyku",
  boughtAgo: (d) => (d === 0 ? "kupione dziś" : d === 1 ? "kupione 1 dzień temu" : `kupione ${d} dni temu`),
  check: "sprawdź",
  editTitle: "Edytuj produkt",
  name: "Nazwa",
  qty: "Ilość",
  unit: "Jednostka",
  note: "Notatka",
  category: "Kategoria",
  priceUnit: "Cena za jednostkę",
  save: "Zapisz",
  remove: "Usuń",
  close: "Zamknij",
  back: "Wstecz",
  finishTitle: "Zakończ zakupy",
  store: "Sklep (opcjonalnie)",
  storePlaceholder: "Biedronka",
  menuCategories: "Kategorie",
  menuSettings: "Ustawienia",
  recategorize: "Zapisz i przelicz kategorie",
  recategorizeHint: "Przypisuje kategorie na nowo według słów kluczowych. Użyj po ich zmianie. Kategorie ustawione ręcznie zostają, dobrane przez AI mogą się zmienić.",
  recategorized: (n) => `Przeliczono: ${n}`,
  adminOnly: "Tylko administrator może zmieniać ustawienia i kategorie.",
  categoriesTitle: "Kategorie (kolejność = trasa w sklepie)",
  addCategory: "Dodaj kategorię",
  newCategory: "Nowa kategoria",
  hidden: "Ukryta",
  keywords: "Słowa kluczowe (po przecinku)",
  icon: "Ikona (mdi:…)",
  up: "W górę",
  down: "W dół",
  settingsTitle: "Ustawienia",
  saved: "Zapisano",
  offline: "Offline — zmiany zostaną wysłane",
  offlineSince: (when) => `Offline — lista z ${when}, zmiany zostaną wysłane`,
  newBadge: "nowe",
  aiPending: "AI dobiera kategorię",
  receipt: "Paragon",
  receiptTake: "Zrób zdjęcie",
  receiptPick: "Wybierz plik",
  receiptTooBig: "Plik jest większy niż 10 MB",
  receiptProcessing: "Odczytuję paragon…",
  receiptFailed: "Nie udało się odczytać paragonu",
  receiptReview: "Sprawdź paragon",
  receiptProduct: "Produkt",
  receiptPrice: "Cena",
  receiptSkip: "Pomiń",
  receiptUnskip: "Przywróć",
  receiptNew: "➕ nowy produkt",
  receiptNewNamed: (name) => `➕ nowy produkt „${name}”`,
  receiptKnown: "✓ znany produkt",
  receiptSkipped: "pominięte",
  receiptNeedName: "Wpisz nazwę albo pomiń zaznaczone pozycje",
  receiptConfirm: "Zatwierdź",
  receiptDiscard: "Odrzuć",
  receiptSumWarn: (c, t) => `Suma pozycji ${c} różni się od sumy z paragonu ${t}`,
  receiptDeposits: "Kaucje",
  receiptDiscount: "rabat",
  receiptPrivacy: "Przy providerze chmurowym zdjęcie trafia do tego providera.",
  createButton: "Utwórz moje zakupy",
  createHint: "Możesz podyktować listę: dotknij mikrofonu na klawiaturze telefonu. Możesz też ją wpisać.",
  createHintWindows: "Możesz podyktować listę: naciśnij Win+H. Możesz też ją wpisać.",
  createPlaceholder: "np. mleko 2 szt, chleb, masło",
  createFrequent: "Najczęściej kupowane",
  createNext: "Dalej",
  createEmpty: "Wpisz lub wybierz co najmniej jeden produkt",
  addNoPreview: "Dodaj bez podglądu",
  offlineNoPreview: "Bez internetu lista zostanie rozdzielona po połączeniu.",
  recentTitle: "Ostatnio wklejone (to urządzenie)",
  recentClear: "Wyczyść",
  recentUse: "Wstaw",
  stockAdd: "Dodaj produkt do zapasów",
  stockLow: "Poniżej progu",
  stockOk: "W porządku",
  stockCount: (n) => `${n} ${plural(n, "produkt", "produkty", "produktów")}`,
  stockLowCount: (n) => `${n} poniżej progu`,
  stockMin: (v) => `próg ${v}`,
  stockOnList: (v) => (v ? `na liście: ${v}` : "na liście"),
  stockNotOnList: "nie ma na liście",
  stockAfterSync: "dopisze po połączeniu",
  stockCheck: "sprawdź stan po zakupach",
  stockEmpty: "Nie pilnujesz jeszcze żadnych zapasów.",
  stockEmptyHint: "Dodaj na dole produkt, który ma być zawsze w domu, np. cukier. Gdy będzie go mniej niż próg, Koszyk dopisze go do listy.",
  stockHave: "Mam w domu",
  stockMinLabel: "Próg (dopisz, gdy będzie mniej niż)",
  stockHint: "Gdy stan spadnie poniżej progu, brakująca ilość trafi na listę. Po „Zakończ zakupy” kupiona ilość doliczy się do stanu.",
  stockRemove: "Usuń z zapasów",
  stockRemoved: "Usunięto z zapasów",
  stockSkipped: (names) => `Sprawdź stan zapasów: ${names.join(", ")}`,
  less: "Mniej",
  plus: "Więcej",
  badNumber: "Wpisz liczbę 0 lub większą",
  products: "Produkty",
  productsSearch: "Szukaj",
  allCategories: "Wszystkie kategorie",
  productAdd: "Dodaj",
  productNew: "Nowy produkt",
  productView: "Produkt",
  productBought: (n) => (n ? `kupione ${n}×` : "jeszcze niekupione"),
  productsNone: "Brak pasujących produktów",
  productsReadOnly: "Tylko podgląd",
  priceHistory: "Historia cen",
  priceHistoryNone: "Brak zapisanych cen",
  priceHistoryOffline: "Historia cen wymaga połączenia",
  history: "Historia zakupów",
  historyNone: "Nie ma jeszcze zakończonych zakupów",
  historyOffline: "Historia zakupów wymaga połączenia",
  historyHint: "≈ to szacunek z zapisanych cen. Kwoty bez ≈ pochodzą z paragonów. Historia obejmuje ostatnie 365 dni.",
  historyHintNoPrices: "Historia obejmuje ostatnie 365 dni.",
  loading: "Wczytywanie…",
  trips: (n) => `${n} ${plural(n, "wizyta", "wizyty", "wizyt")}`,
  tripNoStore: "Bez nazwy sklepu",
  tripReceipt: "Z paragonu",
  tripEstimate: "Szacunek",
  tripNoPrices: "Brak cen",
  tripPriced: (k, n) => `${k} z ${n} ${plural(n, "produktu", "produktów", "produktów")} z ceną`,
  tripReceiptHint: "Ceny przy produktach pochodzą z bazy, więc ich suma może różnić się od paragonu.",
  autoCategory: "— dobierz automatycznie —",
  nameRequired: "Wpisz nazwę",
  waiting: "Zapisano na telefonie, wyśle się po połączeniu",
  rejected: (msg) => `Nie zapisano zmiany: ${msg}`,
  editorsTitle: "Kto może edytować bazę produktów",
  editorsAdmin: (name) => `${name} (administrator, zawsze)`,
  editorsHint: "Zapasy może zmieniać każdy domownik. Pozostałe osoby widzą bazę produktów bez możliwości edycji.",
  editorsOffline: "Lista osób wymaga połączenia.",
  error: "Błąd",
  pricePlaceholder: "cena",
  priceOk: "OK",
  queuedBadge: "czeka na wysłanie",
  language: "Język",
  cardDescription: "Lista zakupów z kategoriami, pamięcią produktów i cenami (integracja Koszyk).",
  units: {},
  openSidebar: "Otwórz menu boczne",
  settingLabels: {
    sidebar_panel: "Pokazuj „Zakupy” w menu bocznym",
    ai_enabled: "Włącz AI",
    ai_paste_mode: "AI jako domyślny tryb wklejania",
    ai_timeout_s: "Limit czasu AI (s)",
    recent_badge_days: "Etykieta „kupione X dni temu” (dni)",
    sort_within_category: "Sortowanie w kategorii",
    show_prices: "Pokazuj ceny",
    ask_price_on_buy: "Pytaj o cenę przy odhaczaniu",
    auto_finish_hours: "Auto-zakończenie zakupów (h, 0 = wył.)",
    currency: "Waluta",
    receipt_retention_days: "Przechowuj paragony (dni, 0 = po zatwierdzeniu)",
    backup_keep: "Liczba backupów",
    settings_admin_only: "Ustawienia tylko dla administratorów",
  },
  sortAlpha: "Alfabetycznie",
  sortAdded: "Wg kolejności dodania",
  categoryStyleLabel: "Wygląd kategorii",
  categoryStyles: {
    classic: "Klasyczny (bez kolorów)",
    tinted: "A — tonowany nagłówek",
    cards: "B — karty sekcji",
    accent: "C — pasek akcentu",
  },
  /* server errors by key (messages.py) */
  errors: {
    name_required: "Wpisz nazwę produktu",
    product_exists: ({ name }) => `Taki produkt już istnieje: ${name}`,
    no_category: "Nie ma takiej kategorii",
    product_gone: "Tego produktu już nie ma",
    product_on_list: "Produkt jest na liście zakupów. Najpierw usuń go z listy",
    product_in_stock: "Produkt jest w zapasach. Najpierw usuń go z zapasów",
    stock_gone: "Tego produktu nie ma już w zapasach",
    undo_expired: "Nie można już cofnąć tej operacji",
    item_gone: "Ta pozycja już nie istnieje",
    nothing_bought: "Nic jeszcze nie kupiono",
    trip_gone: "Tych zakupów nie ma już w historii",
    receipt_not_waiting: "Ten paragon nie czeka na zatwierdzenie",
    too_many_items: ({ count, limit }) => `Za dużo pozycji naraz (${count}). Limit to ${limit}`,
    not_configured: "Integracja Koszyk nie jest skonfigurowana",
    admin_settings: "Tylko administrator może zmieniać ustawienia",
    admin_permissions: "Tylko administrator może nadawać uprawnienia",
    no_product_permission: "Nie masz uprawnień do zmiany bazy produktów",
    no_ai_entity: "Brak encji AI Task z obsługą załączników",
    file_too_big: "Plik jest większy niż 10 MB",
    no_file: "Brak pliku",
    bad_file_type: "Dozwolone są tylko zdjęcia (JPG, PNG, WEBP, HEIC) i PDF",
  },
};

const STRINGS_EN = {
  addPlaceholder: "Add a product",
  paste: "Paste",
  tabTodo: "To buy",
  tabBought: "Bought",
  tabStock: "Stock",
  more: "More",
  cart: "basket",
  ofTotal: "of",
  withPrice: "with price",
  done: "Done",
  emptyTodoButton: "Paste a list from your household",
  emptyTodoHint: "or add a product below",
  emptyBought: "Nothing bought yet",
  total: "Total",
  finish: "Finish shopping",
  undo: "Undo",
  boughtToast: "Bought",
  unboughtToast: "Restored",
  removedToast: "Removed",
  alreadyOnList: "Already on the list",
  alreadyInCart: "Already in the basket",
  addAnyway: "Add anyway",
  qtyIncreased: "Quantity increased",
  addedN: (n) => `Added ${n} ${n === 1 ? "product" : "products"}`,
  finishedToast: "Shopping saved",
  importTitle: "Paste a list",
  importPlaceholder: "Paste the message with the shopping list here…",
  split: "Split",
  modeAi: "✨ AI mode",
  modeLocal: "Local mode",
  recognized: (n) => `Recognised ${n} ${n === 1 ? "item" : "items"}`,
  addN: (n) => `Add ${n}`,
  pasteAtLeastOne: "Paste at least one product",
  aiFallback: "AI unavailable, local mode was used",
  fromWhom: "From",
  nobody: "—",
  onList: "already on the list",
  inCart: "in the basket",
  boughtAgo: (d) => (d === 0 ? "bought today" : d === 1 ? "bought 1 day ago" : `bought ${d} days ago`),
  check: "check",
  editTitle: "Edit product",
  name: "Name",
  qty: "Quantity",
  unit: "Unit",
  note: "Note",
  category: "Category",
  priceUnit: "Price per unit",
  save: "Save",
  remove: "Delete",
  close: "Close",
  back: "Back",
  finishTitle: "Finish shopping",
  store: "Shop (optional)",
  storePlaceholder: "e.g. Lidl",
  menuCategories: "Categories",
  menuSettings: "Settings",
  recategorize: "Save and recalculate categories",
  recategorizeHint: "Assigns categories again by keywords. Use it after changing them. Categories set by hand stay, the ones picked by AI may change.",
  recategorized: (n) => `Recalculated: ${n}`,
  adminOnly: "Only an administrator can change settings and categories.",
  categoriesTitle: "Categories (order = route through the shop)",
  addCategory: "Add category",
  newCategory: "New category",
  hidden: "Hidden",
  keywords: "Keywords (comma separated)",
  icon: "Icon (mdi:…)",
  up: "Up",
  down: "Down",
  settingsTitle: "Settings",
  saved: "Saved",
  offline: "Offline: changes will be sent later",
  offlineSince: (when) => `Offline: list from ${when}, changes will be sent later`,
  newBadge: "new",
  aiPending: "AI is picking a category",
  receipt: "Receipt",
  receiptTake: "Take a photo",
  receiptPick: "Choose a file",
  receiptTooBig: "The file is larger than 10 MB",
  receiptProcessing: "Reading the receipt…",
  receiptFailed: "The receipt could not be read",
  receiptReview: "Check the receipt",
  receiptProduct: "Product",
  receiptPrice: "Price",
  receiptSkip: "Skip",
  receiptUnskip: "Restore",
  receiptNew: "➕ new product",
  receiptNewNamed: (name) => `➕ new product “${name}”`,
  receiptKnown: "✓ known product",
  receiptSkipped: "skipped",
  receiptNeedName: "Enter a name or skip the marked items",
  receiptConfirm: "Confirm",
  receiptDiscard: "Discard",
  receiptSumWarn: (c, t) => `The sum of items ${c} differs from the receipt total ${t}`,
  receiptDeposits: "Deposits",
  receiptDiscount: "discount",
  receiptPrivacy: "With a cloud provider the photo is sent to that provider.",
  createButton: "Create my shopping list",
  createHint: "You can dictate the list: tap the microphone on your phone keyboard. You can also type it.",
  createHintWindows: "You can dictate the list: press Win+H. You can also type it.",
  createPlaceholder: "e.g. 2 pcs milk, bread, butter",
  createFrequent: "Bought most often",
  createNext: "Next",
  createEmpty: "Type or choose at least one product",
  addNoPreview: "Add without preview",
  offlineNoPreview: "Without internet the list will be split after reconnecting.",
  recentTitle: "Recently pasted (this device)",
  recentClear: "Clear",
  recentUse: "Insert",
  stockAdd: "Add a product to the stock",
  stockLow: "Below minimum",
  stockOk: "All good",
  stockCount: (n) => `${n} ${n === 1 ? "product" : "products"}`,
  stockLowCount: (n) => `${n} below minimum`,
  stockMin: (v) => `minimum ${v}`,
  stockOnList: (v) => (v ? `on the list: ${v}` : "on the list"),
  stockNotOnList: "not on the list",
  stockAfterSync: "will be added after reconnecting",
  stockCheck: "check the amount after shopping",
  stockEmpty: "You are not tracking any stock yet.",
  stockEmptyHint: "Below, add a product that should always be at home, e.g. sugar. When there is less than the minimum, Koszyk adds it to the list.",
  stockHave: "At home",
  stockMinLabel: "Minimum (add when there is less than)",
  stockHint: "When the amount drops below the minimum, the missing quantity goes to the list. After “Finish shopping” the bought quantity is added to the stock.",
  stockRemove: "Remove from stock",
  stockRemoved: "Removed from stock",
  stockSkipped: (names) => `Check the stock: ${names.join(", ")}`,
  less: "Less",
  plus: "More",
  badNumber: "Enter a number, 0 or more",
  products: "Products",
  productsSearch: "Search",
  allCategories: "All categories",
  productAdd: "Add",
  productNew: "New product",
  productView: "Product",
  productBought: (n) => (n ? `bought ${n}×` : "not bought yet"),
  productsNone: "No matching products",
  productsReadOnly: "View only",
  priceHistory: "Price history",
  priceHistoryNone: "No saved prices",
  priceHistoryOffline: "Price history needs a connection",
  history: "Shopping history",
  historyNone: "No finished shopping yet",
  historyOffline: "Shopping history needs a connection",
  historyHint: "≈ is an estimate from saved prices. Amounts without ≈ come from receipts. The history covers the last 365 days.",
  historyHintNoPrices: "The history covers the last 365 days.",
  loading: "Loading…",
  trips: (n) => `${n} ${n === 1 ? "trip" : "trips"}`,
  tripNoStore: "No shop name",
  tripReceipt: "From receipt",
  tripEstimate: "Estimate",
  tripNoPrices: "No prices",
  tripPriced: (k, n) => `${k} of ${n} ${n === 1 ? "product" : "products"} with price`,
  tripReceiptHint: "Item prices come from the product list, so their sum may differ from the receipt.",
  autoCategory: "— pick automatically —",
  nameRequired: "Enter a name",
  waiting: "Saved on this device, will be sent after reconnecting",
  rejected: (msg) => `The change was not saved: ${msg}`,
  editorsTitle: "Who can edit the product list",
  editorsAdmin: (name) => `${name} (administrator, always)`,
  editorsHint: "Everyone in the household can change the stock. Other people can see the product list but not edit it.",
  editorsOffline: "The list of people needs a connection.",
  error: "Error",
  pricePlaceholder: "price",
  priceOk: "OK",
  queuedBadge: "waiting to be sent",
  language: "Language",
  cardDescription: "Shopping list with categories, product memory and prices (Koszyk integration).",
  units: { szt: "pcs", opak: "pack" },
  openSidebar: "Open the sidebar",
  settingLabels: {
    sidebar_panel: "Show “Shopping” in the sidebar",
    ai_enabled: "Enable AI",
    ai_paste_mode: "AI as the default paste mode",
    ai_timeout_s: "AI timeout (s)",
    recent_badge_days: "“Bought X days ago” label (days)",
    sort_within_category: "Sorting within a category",
    show_prices: "Show prices",
    ask_price_on_buy: "Ask for the price when checking off",
    auto_finish_hours: "Finish shopping automatically (h, 0 = off)",
    currency: "Currency",
    receipt_retention_days: "Keep receipts (days, 0 = until confirmed)",
    backup_keep: "Number of backups",
    settings_admin_only: "Settings for administrators only",
  },
  sortAlpha: "Alphabetically",
  sortAdded: "By order added",
  categoryStyleLabel: "Category style",
  categoryStyles: {
    classic: "Classic (no colours)",
    tinted: "A — tinted header",
    cards: "B — section cards",
    accent: "C — accent bar",
  },
  /* server errors by key (messages.py) */
  errors: {
    name_required: "Enter a product name",
    product_exists: ({ name }) => `This product already exists: ${name}`,
    no_category: "There is no such category",
    product_gone: "This product no longer exists",
    product_on_list: "The product is on the shopping list. Remove it from the list first",
    product_in_stock: "The product is in the pantry. Remove it from the pantry first",
    stock_gone: "This product is no longer in the pantry",
    undo_expired: "This change can no longer be undone",
    item_gone: "This item no longer exists",
    nothing_bought: "Nothing has been bought yet",
    trip_gone: "This shopping trip is no longer in the history",
    receipt_not_waiting: "This receipt is not waiting for confirmation",
    too_many_items: ({ count, limit }) => `Too many items at once (${count}). The limit is ${limit}`,
    not_configured: "The Koszyk integration is not configured",
    admin_settings: "Only an administrator can change the settings",
    admin_permissions: "Only an administrator can grant permissions",
    no_product_permission: "You are not allowed to change the product list",
    no_ai_entity: "There is no AI Task entity that supports attachments",
    file_too_big: "The file is larger than 10 MB",
    no_file: "No file was sent",
    bad_file_type: "Only photos (JPG, PNG, WEBP, HEIC) and PDF files are allowed",
  },
};

/* The language is chosen separately on each device. Without a choice: Polish when Home Assistant is in Polish, English otherwise. */
const LANGS = { pl: STRINGS_PL, en: STRINGS_EN };
const LS_LANG = "koszyk-lang-v1";
const LANG_EVENT = "koszyk-language";
let LANG, STRINGS, LOCALE;
function applyLanguage(code) {
  let saved = null;
  try { saved = localStorage.getItem(LS_LANG); } catch (e) { /* localStorage disabled */ }
  const lang = Object.hasOwn(LANGS, saved || "") ? saved : /^pl\b/i.test(code || "") ? "pl" : "en";
  if (lang === LANG) return;
  LANG = lang;
  STRINGS = LANGS[lang];
  LOCALE = lang === "pl" ? "pl-PL" : (navigator.languages || []).find((l) => /^en-/i.test(l)) || "en-GB";
  window.dispatchEvent(new Event(LANG_EVENT)); // every card on the page rebuilds itself
}
applyLanguage(document.documentElement.lang || navigator.language);

/* Fixed hue of every default category; neighbours on the route through the shop differ in colour.
   Custom categories get a hue computed from their id, "Other" stays grey. */
const CATEGORY_HUES = {
  warzywa_owoce: 110, garmazerka: 30, nabial: 48, mieso_wedliny: 0, ryby: 185, przyprawy: 15, slodycze: 320,
  suche: 55, kawa_herbata: 25, konserwy: 140, sniadaniowe: 45, pieczenie: 270, pieczywo: 35, chemia: 195,
  papier: 230, higiena: 290, napoje: 205, alkohol: 345, mrozonki: 180, dziecko: 300, zwierzeta: 80, apteka: 160, dom: 250,
};
function categoryHue(id) {
  if (id in CATEGORY_HUES) return CATEGORY_HUES[id];
  let hash = 0;
  for (const ch of String(id)) hash = (hash * 31 + ch.charCodeAt(0)) % 360;
  return hash;
}

const UNITS = ["szt", "kg", "g", "dag", "l", "ml", "opak"];
const LS_SNAPSHOT = "koszyk-snapshot-v1";
const LS_QUEUE = "koszyk-queue-v1";
const LS_COLLAPSED = "koszyk-collapsed-v1";
const LS_RECENT = "koszyk-recent-v1";
const RECENT_MAX = 3;
const FREQUENT_MAX = 12;
const STOCK_STEP = { kg: 0.5, l: 0.5, g: 100, dag: 10, ml: 100 }; // other units: 1
const STOCK_HOLD_MS = 2500;
/* The integration is still starting (Home Assistant restart): queued changes must be kept and sent later. */
const NOT_READY = new Set(["not_loaded", "unknown_command"]);

function plural(n, one, few, many) {
  if (n === 1) return one;
  const d = n % 10, t = n % 100;
  return d >= 2 && d <= 4 && (t < 12 || t > 14) ? few : many;
}

/* ------------------------------------------------------------------ DOM helpers */

function h(tag, props, ...children) {
  const el = document.createElement(tag);
  if (props) {
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "class") el.className = value;
      else if (key === "text") el.textContent = value;
      else if (key === "style") el.style.cssText = value;
      else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
      else if (["value", "checked", "disabled", "selected", "type", "placeholder", "inputMode"].includes(key)) el[key] = value;
      else el.setAttribute(key, value === true ? "" : String(value));
    }
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

function icon(name, cls) {
  const el = document.createElement("ha-icon");
  el.setAttribute("icon", name);
  if (cls) el.className = cls;
  return el;
}

/* ------------------------------------------------------------------ normalisation (same as normalize.py) */

const PL_MAP = { ą: "a", ć: "c", ę: "e", ł: "l", ń: "n", ó: "o", ś: "s", ź: "z", ż: "z" };
function fold(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/[ąćęłńóśźż]/g, (c) => PL_MAP[c])
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "");
}
function normName(text) {
  return fold(text).split(/\s+/).filter(Boolean).join(" ");
}
function wordPrefix(text, q) {
  if (text.startsWith(q)) return true;
  for (let i = 0; i < text.length; i++) if (text[i] === " " && text.slice(i + 1).startsWith(q)) return true;
  return false;
}

/* "" → null, number ≥ 0 → number, anything else → undefined (error) */
function parseAmount(raw) {
  const text = String(raw).trim().replace(",", ".");
  if (!text) return null;
  const value = Number(text);
  return Number.isFinite(value) && value >= 0 && value <= 100000 ? value : undefined;
}

function opId() {
  return "op_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
}

/* ------------------------------------------------------------------ styles */

const STYLE = `
:host { display: block; }
ha-card { overflow: hidden; display: flex; flex-direction: column; position: relative; }
:host([panel]) ha-card { height: calc(100vh - var(--header-height, 56px) - env(safe-area-inset-top, 0px)); border-radius: 0; }
:host([fill]) ha-card { height: 100%; border: 0; }
.wrap { display: flex; flex-direction: column; min-height: 0; flex: 1; }
.hdr { padding: 6px 12px 0; order: 1; }
:host([dock-top]) .hdr { order: 3; }
.hdr-line { display: flex; align-items: baseline; gap: 8px; font-size: 13px; line-height: 18px; color: var(--secondary-text-color); }
.hdr-count { color: var(--primary-text-color); font-weight: 600; }
.hdr-sum { margin-left: auto; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bar { height: 4px; border-radius: 2px; background: var(--divider-color); margin: 4px 0 2px; overflow: hidden; }
.bar > div { height: 100%; width: 0; background: var(--primary-color); transition: width .25s; }
.offline { display: none; font-size: 12px; padding: 4px 12px; background: var(--warning-color, #ffa600); color: #000; order: 0; }
:host([offline]) .offline { display: block; }
.list { order: 4; flex: 1; overflow-y: auto; padding: 2px 0 8px; min-height: 60px; -webkit-overflow-scrolling: touch; }
:host(:not([panel])) .list { max-height: none; }
:host([wide]) .list.cols { column-count: var(--koszyk-cols, 2); column-gap: 16px; padding: 2px 8px 8px; }
.cat { break-inside: avoid; }
.cat-h { display: flex; align-items: center; gap: 6px; height: 24px; padding: 4px 12px 0; font-size: 12px; font-weight: 600;
  color: var(--secondary-text-color); cursor: pointer; user-select: none; -webkit-user-select: none; }
.cat-h ha-icon { --mdc-icon-size: 16px; }
.cat-h .prog { margin-left: auto; font-weight: 400; }
.cat-h .chev { --mdc-icon-size: 16px; transition: transform .15s; }
.cat.collapsed .chev { transform: rotate(-90deg); }
.cat.collapsed .rows { display: none; }
/* category look (category_style setting); colours are mixed with the theme text colour, so they work in light and dark themes */
.cat { --cat-c: hsl(var(--cat-h, 0) var(--cat-s, 65%) 50%); --cat-t: color-mix(in srgb, var(--cat-c) 60%, var(--primary-text-color)); }
:host([catstyle=tinted]) .cat-h { height: 30px; padding: 0 12px; margin-top: 2px; color: var(--cat-t);
  background: color-mix(in srgb, var(--cat-c) 16%, transparent); }
:host([catstyle=cards]) .list { padding: 6px 8px 8px; }
:host([catstyle=cards]) .cat { margin-bottom: 8px; border-radius: 12px; overflow: hidden; border: 1px solid var(--divider-color);
  background: color-mix(in srgb, var(--primary-text-color) 4%, transparent); }
:host([catstyle=cards]) .cat-h { height: 34px; padding: 2px 10px 0; color: var(--primary-text-color); }
:host([catstyle=cards]) .cat-h ha-icon:first-child { width: 24px; height: 24px; border-radius: 7px; display: inline-flex; align-items: center;
  justify-content: center; color: var(--cat-t); background: color-mix(in srgb, var(--cat-c) 22%, transparent); }
:host([catstyle=cards]) .rows .row + .row { border-top: 1px solid var(--divider-color); }
:host([catstyle=accent]) .cat { border-left: 4px solid var(--cat-c); }
:host([catstyle=accent]) .cat:nth-child(even) { background: color-mix(in srgb, var(--primary-text-color) 4%, transparent); }
:host([catstyle=accent]) .cat-h { height: 28px; padding: 2px 12px 0 8px; color: var(--cat-t); text-transform: uppercase; letter-spacing: .04em; font-size: 11px; }
:host([catstyle=accent]) .cat .row { padding-left: 8px; }
.row { display: flex; align-items: center; gap: 8px; min-height: 36px; padding: 4px 8px 4px 12px; font-size: 14px;
  cursor: pointer; user-select: none; -webkit-user-select: none; -webkit-tap-highlight-color: transparent;
  touch-action: manipulation; border-bottom: 1px solid transparent; }
:host([density=normal]) .row { min-height: 44px; font-size: 15px; }
.row:active { background: var(--secondary-background-color); }
.row.flash { animation: flash 1.5s; }
@keyframes flash { 0%, 60% { background: color-mix(in srgb, var(--primary-color) 25%, transparent); } 100% { background: transparent; } }
.chk { flex: none; width: 18px; height: 18px; border-radius: 50%; border: 2px solid var(--secondary-text-color); box-sizing: border-box;
  display: flex; align-items: center; justify-content: center; }
.row.bought .chk { background: var(--primary-color); border-color: var(--primary-color); }
.row.bought .chk::after { content: ""; width: 5px; height: 9px; border: solid var(--text-primary-color, #fff); border-width: 0 2px 2px 0; transform: translateY(-1px) rotate(45deg); }
.main { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 6px; overflow: hidden; white-space: nowrap; }
.name { color: var(--primary-text-color); flex: none; max-width: 70%; overflow: hidden; text-overflow: ellipsis; }
.meta, .note, .badge { font-size: 12px; color: var(--secondary-text-color); }
.meta::before, .note::before { content: "·"; margin-right: 6px; }
.note { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.badge { flex: none; color: var(--disabled-text-color, var(--secondary-text-color)); }
.badge.new { color: var(--primary-color); font-weight: 600; }
.price { flex: none; font-size: 12px; color: var(--secondary-text-color); min-width: 36px; text-align: right; font-variant-numeric: tabular-nums; }
.price.hist { font-style: italic; }
.price input { width: 64px; font: inherit; font-size: 13px; padding: 4px; border: 1px solid var(--primary-color); border-radius: 6px;
  background: var(--card-background-color); color: var(--primary-text-color); text-align: right; }
.row.bought .price { min-width: 48px; padding: 6px 0; }
.row.queued { opacity: .75; }
.row.queued .chk { border-style: dashed; }
.pencil { display: none; flex: none; background: none; border: 0; padding: 2px; color: var(--secondary-text-color); cursor: pointer; }
.pencil ha-icon { --mdc-icon-size: 16px; }
@media (hover: hover) { .row:hover .pencil { display: inline-flex; } }
.ai { --mdc-icon-size: 14px; color: var(--accent-color, var(--primary-color)); flex: none; }
.donecats { display: flex; gap: 6px; align-items: center; padding: 8px 12px; font-size: 12px; color: var(--secondary-text-color); break-inside: avoid; }
.donecats ha-icon { --mdc-icon-size: 16px; color: var(--primary-color); }
.empty { padding: 28px 16px; text-align: center; color: var(--secondary-text-color); font-size: 13px; }
.empty .big { margin-bottom: 8px; }
.list.cols .empty { column-span: all; }
.foot { padding: 8px 12px 4px; display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--secondary-text-color); }
.foot .sum { flex: 1; }
.dock { order: 6; border-top: 1px solid var(--divider-color); padding: 6px 8px calc(4px + env(safe-area-inset-bottom, 0px)); position: relative;
  background: var(--card-background-color, var(--ha-card-background)); }
:host([dock-top]) .dock { order: 2; border-top: 0; border-bottom: 1px solid var(--divider-color); padding-bottom: 4px; }
.dock-row { display: flex; gap: 6px; align-items: center; }
.add { flex: 1; min-width: 0; height: 40px; box-sizing: border-box; border-radius: 20px; border: 1px solid var(--divider-color);
  padding: 0 14px; font-size: 16px; background: var(--secondary-background-color); color: var(--primary-text-color); outline: none; }
.add:focus { border-color: var(--primary-color); }
.btn { height: 40px; border-radius: 20px; border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color);
  display: inline-flex; align-items: center; gap: 4px; padding: 0 12px; font-size: 13px; cursor: pointer; flex: none; }
.btn ha-icon { --mdc-icon-size: 18px; }
.btn.icon { width: 40px; padding: 0; justify-content: center; }
.btn.fill { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
.btn.busy ha-icon { animation: spin 1.2s linear infinite; }
.btn .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent-color, var(--primary-color)); }
@keyframes spin { to { transform: rotate(360deg); } }
.tabs { display: flex; margin-top: 4px; }
.tab { flex: 1; height: 36px; border: 0; background: none; color: var(--secondary-text-color); font-size: 13px; cursor: pointer;
  border-bottom: 2px solid transparent; display: inline-flex; align-items: center; justify-content: center; gap: 4px; }
.tab ha-icon { --mdc-icon-size: 16px; }
.tab[aria-selected=true] { color: var(--primary-color); border-bottom-color: var(--primary-color); font-weight: 600; }
.tab.more { flex: 0 0 44px; }
.ac { position: absolute; left: 8px; right: 8px; bottom: calc(100% + 4px); background: var(--card-background-color, #fff);
  border: 1px solid var(--divider-color); border-radius: 12px; box-shadow: 0 4px 16px rgba(0,0,0,.25); overflow: hidden; z-index: 5; display: none; }
:host([dock-top]) .ac { bottom: auto; top: 50px; }
.ac.open { display: block; }
.ac-item { display: flex; align-items: center; gap: 8px; min-height: 40px; padding: 0 12px; font-size: 14px; cursor: pointer; }
.ac-item ha-icon { --mdc-icon-size: 16px; color: var(--secondary-text-color); }
.ac-item .grow { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ac-item.sel, .ac-item:hover { background: var(--secondary-background-color); }
.toast { order: 5; display: none; margin: 4px 8px; padding: 8px 12px; border-radius: 10px; background: var(--primary-text-color);
  color: var(--card-background-color, #fff); font-size: 13px; align-items: center; gap: 10px; }
.toast.show { display: flex; }
.toast .msg { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.toast button { background: none; border: 0; color: var(--primary-color); font-weight: 700; font-size: 13px; cursor: pointer; padding: 4px; }
.toast input { width: 70px; font: inherit; padding: 2px 6px; border-radius: 6px; border: 0; }
.scrim { position: fixed; inset: 0; background: rgba(0,0,0,.45); z-index: 10; display: flex; align-items: flex-end; justify-content: center; }
.sheet { background: var(--card-background-color, #fff); width: 100%; max-width: 640px; max-height: 88%; border-radius: 16px 16px 0 0; display: flex;
  flex-direction: column; box-shadow: 0 -4px 20px rgba(0,0,0,.3); outline: none; }
.sheet-h { display: flex; align-items: center; gap: 8px; padding: 10px 8px 6px 14px; font-weight: 600; font-size: 15px; }
.sheet-h .t { flex: 1; }
.sheet-h button { background: none; border: 0; color: var(--primary-text-color); cursor: pointer; padding: 6px; display: inline-flex; }
.sheet-b { overflow-y: auto; padding: 4px 14px 8px; flex: 1; -webkit-overflow-scrolling: touch; }
.sheet-f { padding: 8px 14px calc(10px + env(safe-area-inset-bottom, 0px)); display: flex; gap: 8px; align-items: center; border-top: 1px solid var(--divider-color); }
.sheet-f .grow { flex: 1; font-size: 12px; color: var(--secondary-text-color); }
.field { display: flex; flex-direction: column; gap: 2px; margin: 8px 0; font-size: 12px; color: var(--secondary-text-color); }
.field input, .field select, .field textarea, .inp { font: inherit; font-size: 15px; padding: 8px 10px; border-radius: 8px;
  border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); box-sizing: border-box; width: 100%; }
.field textarea { min-height: 180px; resize: vertical; }
.two { display: flex; gap: 8px; } .two > * { flex: 1; }
.inline-err { color: var(--error-color, #db4437); font-size: 12px; margin: 4px 0; }
.notice { font-size: 12px; color: var(--secondary-text-color); margin: 4px 0; }
.pv-cat { font-size: 12px; font-weight: 600; color: var(--secondary-text-color); margin: 10px 0 2px; }
.pv-row { display: flex; align-items: center; gap: 6px; padding: 4px 0; border-bottom: 1px solid var(--divider-color); }
.pv-row input[type=checkbox] { width: 20px; height: 20px; flex: none; }
.pv-row .inp { padding: 4px 6px; font-size: 14px; }
.pv-row .n { flex: 1; min-width: 0; }
.pv-row .q { width: 52px; flex: none; }
.pv-row .u { width: 64px; flex: none; }
.pv-row .c { width: 112px; flex: none; }
.pv-flag { font-size: 11px; color: var(--warning-color, #c77700); white-space: nowrap; }
.menu-item { display: flex; align-items: center; gap: 10px; padding: 12px 4px; cursor: pointer; font-size: 15px; border-bottom: 1px solid var(--divider-color); }
.lang-row { display: flex; align-items: center; gap: 10px; padding: 8px 4px; font-size: 15px; border-bottom: 1px solid var(--divider-color); } .lang-row span { flex: 1; }
.cat-edit { border: 1px solid var(--divider-color); border-radius: 10px; padding: 6px 8px; margin: 6px 0; }
.cat-edit .top { display: flex; gap: 6px; align-items: center; }
.cat-edit .top .inp { flex: 1; }
.cat-edit button { background: none; border: 1px solid var(--divider-color); border-radius: 8px; color: var(--primary-text-color); cursor: pointer; height: 34px; min-width: 34px; }
.chkline { display: flex; align-items: center; gap: 8px; margin: 10px 0; font-size: 14px; color: var(--primary-text-color); }
.rc-line { border: 1px solid var(--divider-color); border-radius: 12px; padding: 8px 10px; margin: 8px 0; font-size: 13px; }
.rc-line .raw { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-family: monospace; font-size: 12px; word-break: break-word;
  color: var(--secondary-text-color); }
.rc-line .f { display: flex; gap: 6px; } .rc-line .f .n { flex: 1; min-width: 0; } .rc-line .f .p { width: 80px; flex: none; }
.rc-line .state { display: flex; justify-content: space-between; margin-top: 4px; font-size: 12px; color: var(--secondary-text-color); }
.rc-line.skipped .f { opacity: .45; }
.rc-line.missing { border-color: var(--error-color, #db4437); }
.link { background: none; border: 0; color: var(--primary-color); font: inherit; font-weight: 600; cursor: pointer; padding: 8px 4px; flex: none; }
.sug { display: none; border: 1px solid var(--divider-color); border-radius: 10px; margin-top: 4px; overflow: hidden; }
.sug.open { display: block; }
.sug button { display: block; width: 100%; text-align: left; background: none; border: 0; color: var(--primary-text-color); font: inherit; font-size: 14px;
  min-height: 40px; padding: 0 10px; cursor: pointer; }
.sug button + button { border-top: 1px solid var(--divider-color); }
.sug button.new { color: var(--primary-color); }
.tab { white-space: nowrap; padding: 0 2px; }
.warnc { color: color-mix(in srgb, var(--warning-color, #ffa600) 75%, var(--primary-text-color)); }
.stock-h { cursor: default; }
.st { display: flex; align-items: center; gap: 4px; min-height: 52px; padding: 2px 8px 2px 12px; }
.st + .st { border-top: 1px solid var(--divider-color); }
.st .txt { flex: 1; min-width: 0; min-height: 48px; background: none; border: 0; padding: 0; text-align: left; font: inherit; color: var(--primary-text-color); cursor: pointer; }
.st .nm { display: block; font-size: 14px; overflow-wrap: anywhere; }
.st .sub { display: block; font-size: 12px; margin-top: 1px; }
.st .sub:not(.warnc) { color: var(--secondary-text-color); }
.step { flex: none; width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color);
  font-size: 20px; line-height: 1; cursor: pointer; touch-action: manipulation; }
.st b { flex: none; min-width: 58px; text-align: center; font-size: 14px; font-variant-numeric: tabular-nums; }
.pr { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 48px; padding: 4px; border: 0; border-bottom: 1px solid var(--divider-color); background: none;
  color: var(--primary-text-color); font: inherit; font-size: 14px; text-align: left; }
button.pr { cursor: pointer; }
.pr .txt { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.pr .sub { display: block; font-size: 12px; color: var(--secondary-text-color); }
.pr .v { flex: none; font-variant-numeric: tabular-nums; }
.pr ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color); }
.total { display: flex; align-items: baseline; gap: 8px; padding: 4px 4px 10px; } .total .txt { flex: 1; min-width: 0; font-size: 14px; }
.total .sub { display: block; font-size: 12px; color: var(--secondary-text-color); } .total b { flex: none; font-size: 20px; font-variant-numeric: tabular-nums; }
.srow { display: flex; gap: 8px; position: sticky; top: -4px; background: var(--card-background-color, #fff); padding: 4px 0 6px; } .srow .inp { flex: 1; min-width: 0; }
.sect { display: flex; justify-content: space-between; align-items: center; font-size: 12px; font-weight: 600; color: var(--secondary-text-color); margin: 10px 0 4px; }
.rec { display: flex; align-items: center; gap: 8px; border: 1px solid var(--divider-color); border-radius: 10px; padding: 4px 10px; margin: 6px 0; font-size: 13px; }
.rec .txt { flex: 1; min-width: 0; } .rec .txt > * { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rec .sub { font-size: 12px; color: var(--secondary-text-color); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { min-height: 38px; border: 1px solid var(--divider-color); border-radius: 19px; padding: 0 12px; font: inherit; font-size: 13px; background: none; color: var(--primary-text-color); cursor: pointer; }
.chip[aria-pressed=true] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
.tip { display: flex; gap: 8px; align-items: flex-start; background: color-mix(in srgb, var(--primary-color) 14%, transparent); border-radius: 10px; padding: 9px 10px; font-size: 13px; line-height: 1.35; }
.tip ha-icon { --mdc-icon-size: 20px; color: var(--primary-color); flex: none; }
.field.short textarea { min-height: 96px; }
.empty .col { display: flex; flex-direction: column; gap: 10px; max-width: 300px; margin: 0 auto 10px; }
.empty .col .btn { justify-content: center; height: 46px; border-radius: 23px; font-size: 14px; }
`;

/* ------------------------------------------------------------------ card */

class KoszykCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._hass = null;
    this._data = null;
    this._tab = "todo";
    this._pending = new Map(); // itemId -> status waiting for confirmation from the server
    this._newIds = new Map(); // itemId -> timestamp ("new" label for 10 s)
    this._rows = new Map(); // itemId -> row element
    this._cats = new Map(); // categoryId -> category block
    this._collapsed = new Set(this._loadJSON(LS_COLLAPSED, []));
    this._unsub = null;
    this._subscribing = false;
    this._acIndex = -1;
    this._acItems = [];
    this._toastTimer = null;
    this._long = null;
    this._showCoverage = false;
    this._sheet = null;
    this._receiptState = {};
    this._stockLocal = new Map(); // stock changes waiting for the server: key -> {name, qty, unit, min} | null (removed)
    this._stockBusy = new Map(); // key -> number of changes sent but not confirmed yet
    this._stockHeld = null; // key -> group; the row does not move away from the finger during repeated −/+ taps
    this._stockRows = new Map();
    this._stockBlocks = {};
    this._prodFilter = { query: "", category: "" };
    this.attachShadow({ mode: "open" });
    this._onLanguage = () => this._rebuild();
    this._build();
  }

  /* Language change: texts are part of the DOM, so the screen is built again; data and connection stay. */
  _rebuild() {
    if (this._lang === LANG) return;
    const typed = this._input.value;
    this._closeSheet();
    clearTimeout(this._toastTimer);
    this._clearLong();
    for (const map of [this._rows, this._cats, this._stockRows]) map.clear();
    this._stockBlocks = {};
    this._acItems = [];
    this._acIndex = -1;
    this.shadowRoot.replaceChildren();
    this._build();
    this._input.value = typed;
    this._applyHeader();
    if (this._ro) { this._ro.disconnect(); this._ro.observe(this); } // the number of columns is set on the new list
    this._render();
    this._syncReceipts();
  }

  _applyHeader() {
    this._hdr.style.display = this._config.show_header === false ? "none" : "";
  }

  /* ---------------- Lovelace card API */

  setConfig(config) {
    this._config = {
      default_tab: "todo", show_prices: true, show_header: true, dock_position: "auto",
      collapse_done: true, density: "compact", columns: "auto", ...(config || {}),
    };
    this._tab = ["bought", "stock"].includes(this._config.default_tab) ? this._config.default_tab : "todo";
    this.toggleAttribute("dock-top", this._config.dock_position === "top");
    this.setAttribute("density", this._config.density === "normal" ? "normal" : "compact");
    this._applyHeader();
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (hass && hass.language && hass.language !== this._hassLanguage) {
      this._hassLanguage = hass.language;
      applyLanguage(hass.language);
    }
    if (first || (!this._unsub && !this._subscribing && this.isConnected)) this._subscribe();
  }

  get hass() {
    return this._hass;
  }

  set isPanel(value) {
    this.toggleAttribute("panel", !!value);
  }

  /* for the offline app (login screen) */
  static get language() {
    return LANG;
  }

  static getStubConfig() {
    return { type: "custom:koszyk-card" };
  }

  getCardSize() {
    return 8;
  }

  connectedCallback() {
    window.addEventListener(LANG_EVENT, this._onLanguage);
    this._rebuild(); // the language may have changed while the card was detached
    if (this._hass && !this._unsub && !this._subscribing) this._subscribe();
    this._keyHandler = (ev) => this._onGlobalKey(ev);
    window.addEventListener("keydown", this._keyHandler);
    if (!this._ro && window.ResizeObserver) {
      this._ro = new ResizeObserver((entries) => {
        const width = entries[0].contentRect.width;
        const cols = this._config.columns;
        const wide = width >= 900 && cols !== 1 && cols !== "1";
        this.toggleAttribute("wide", wide);
        const n = cols === "auto" || !cols ? (width >= 1300 ? 3 : 2) : Number(cols);
        this._list.style.setProperty("--koszyk-cols", String(n));
        this._list.classList.toggle("cols", wide && n > 1);
      });
      this._ro.observe(this);
    }
  }

  disconnectedCallback() {
    window.removeEventListener(LANG_EVENT, this._onLanguage);
    window.removeEventListener("keydown", this._keyHandler);
    clearTimeout(this._readyTimer);
    if (this._unsub) {
      this._unsub.then((u) => u && u()).catch(() => {});
      this._unsub = null;
    }
    if (this._connListeners && this._hass) {
      const conn = this._hass.connection;
      conn.removeEventListener("ready", this._connListeners.ready);
      conn.removeEventListener("disconnected", this._connListeners.disconnected);
      this._connListeners = null;
    }
  }

  /* ---------------- building the DOM (once) */

  _build() {
    this._lang = LANG;
    const style = h("style", { text: STYLE });
    this._offline = h("div", { class: "offline", text: STRINGS.offline });
    this._hdrCount = h("span", { class: "hdr-count" });
    this._hdrSum = h("span", { class: "hdr-sum", onclick: () => { this._showCoverage = !this._showCoverage; this._renderHeader(); } });
    this._barFill = h("div");
    this._hdr = h("div", { class: "hdr" }, h("div", { class: "hdr-line" }, this._hdrCount, this._hdrSum), h("div", { class: "bar" }, this._barFill));
    this._list = h("div", { class: "list", role: "list" });
    this._toast = h("div", { class: "toast", role: "status", "aria-live": "polite" });

    this._input = h("input", {
      class: "add", type: "text", placeholder: STRINGS.addPlaceholder, enterkeyhint: "enter",
      autocomplete: "off", autocapitalize: "none", spellcheck: "false", "aria-label": STRINGS.addPlaceholder,
    });
    this._input.addEventListener("keydown", (ev) => this._onInputKey(ev));
    this._input.addEventListener("input", () => this._updateAutocomplete());
    this._input.addEventListener("paste", (ev) => this._onPaste(ev));
    this._input.addEventListener("blur", () => setTimeout(() => this._closeAutocomplete(), 150));
    this._ac = h("div", { class: "ac", role: "listbox" });
    this._ac.addEventListener("pointerdown", (ev) => ev.preventDefault()); // do not take the focus from the field
    this._ac.addEventListener("click", (ev) => {
      const el = ev.target.closest(".ac-item");
      if (el) this._pickAutocomplete(Number(el.dataset.idx));
    });

    this._pasteBtn = h("button", { class: "btn", type: "button", "aria-label": STRINGS.paste, onclick: () => this._openImport("") },
      icon("mdi:clipboard-text-outline"), h("span", { text: STRINGS.paste }));
    this._receiptBtn = h("button", { class: "btn icon", type: "button", "aria-label": STRINGS.receipt, style: "display:none", onclick: () => this._onReceiptButton() },
      icon("mdi:receipt-text-outline"));
    this._tabTodo = h("button", { class: "tab", type: "button", role: "tab", onclick: () => this._setTab("todo") });
    this._tabBought = h("button", { class: "tab", type: "button", role: "tab", onclick: () => this._setTab("bought") });
    this._tabStock = h("button", { class: "tab", type: "button", role: "tab", onclick: () => this._setTab("stock") });
    const more = h("button", { class: "tab more", type: "button", "aria-label": STRINGS.more, onclick: () => this._openMenu() }, icon("mdi:dots-horizontal"));
    this._dock = h("div", { class: "dock" },
      this._ac,
      h("div", { class: "dock-row" }, this._input, this._pasteBtn, this._receiptBtn),
      h("div", { class: "tabs", role: "tablist" }, this._tabTodo, this._tabBought, this._tabStock, more),
    );

    this._wrap = h("div", { class: "wrap" }, this._offline, this._hdr, this._list, this._toast, this._dock);
    this._card = h("ha-card", { lang: LANG }, this._wrap);
    this.shadowRoot.append(style, this._card);

    // one delegated listener on the list
    this._list.addEventListener("click", (ev) => this._onListClick(ev));
    this._list.addEventListener("contextmenu", (ev) => {
      const row = ev.target.closest(".row");
      if (!row) return;
      ev.preventDefault();
      if (!this._sheet) this._openEdit(row.dataset.id); // on Android the long press has already opened the edit form
    });
    this._list.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      const target = ev.target.closest(".row, .cat-h");
      if (!target || ev.target !== target) return;
      ev.preventDefault();
      if (target.classList.contains("cat-h")) this._toggleCollapse(target.dataset.cat);
      else if (ev.key === "Enter" && ev.shiftKey) this._openEdit(target.dataset.id);
      else this._toggle(target.dataset.id);
    });
    this._list.addEventListener("pointerdown", (ev) => this._onPointerDown(ev));
    this._list.addEventListener("pointermove", (ev) => this._onPointerMove(ev));
    for (const type of ["pointerup", "pointercancel", "pointerleave"]) this._list.addEventListener(type, () => this._clearLong());
    this._list.addEventListener("scroll", () => this._clearLong(), { passive: true });
  }

  /* ---------------- connection */

  _subscribe() {
    if (!this._hass || !this._hass.connection) return;
    if (!this._data) {
      const cached = this._loadJSON(LS_SNAPSHOT, null);
      if (cached) {
        this._data = cached;
        // check-offs from the offline queue (e.g. after reopening the app without a network)
        for (const msg of this._loadJSON(LS_QUEUE, [])) {
          if (msg.type === "koszyk/item/set_status") this._pending.set(msg.item_id, msg.bought ? "bought" : "todo");
          else if (msg.type.startsWith("koszyk/stock/")) this._applyStock(msg);
        }
        this._render();
      }
    }
    this._subscribing = true;
    const conn = this._hass.connection;
    if (!this._connListeners) {
      this._connListeners = {
        ready: () => { this.toggleAttribute("offline", false); this._onReady(); },
        disconnected: () => this.toggleAttribute("offline", true),
      };
      conn.addEventListener("ready", this._connListeners.ready);
      conn.addEventListener("disconnected", this._connListeners.disconnected);
    }
    this._unsub = conn.subscribeMessage((snapshot) => this._onSnapshot(snapshot), { type: "koszyk/subscribe" });
    this._unsub.then(() => { this._subscribing = false; this._flushQueue(); }).catch((err) => {
      this._subscribing = false;
      this._unsub = null;
      if (err && NOT_READY.has(err.code)) { // Home Assistant is starting after a restart: try again, with the saved list on the screen
        setTimeout(() => { if (this.isConnected && !this._unsub && !this._subscribing) this._subscribe(); }, 5000);
        if (this._data) return;
      }
      this._showEmptyError(this._err(err));
    });
  }

  /* After a Home Assistant restart the connection returns before Koszyk has started: the subscription is lost and must be renewed. */
  async _onReady(resubscribe = false) {
    clearTimeout(this._readyTimer);
    try {
      await this._call("koszyk/settings/get", {});
    } catch (err) {
      if (err && NOT_READY.has(err.code)) this._readyTimer = setTimeout(() => { if (this.isConnected) this._onReady(true); }, 5000);
      return;
    }
    if (resubscribe && this._unsub) {
      const old = this._unsub;
      this._unsub = null;
      old.then((u) => u && u()).catch(() => {});
      this._subscribe();
    } else this._flushQueue();
  }

  _onSnapshot(snapshot) {
    this._data = snapshot;
    try { localStorage.setItem(LS_SNAPSHOT, JSON.stringify(snapshot)); } catch (e) { /* localStorage is full */ }
    this._render();
    this._syncReceipts();
  }

  _online() {
    const conn = this._hass && this._hass.connection;
    return !!conn && conn.connected !== false;
  }

  async _call(type, payload, { queue = false } = {}) {
    const msg = { type, ...payload };
    if (queue) msg.client_op_id = msg.client_op_id || opId();
    const conn = this._hass && this._hass.connection;
    if (queue && (!this._online() || this._loadJSON(LS_QUEUE, []).length)) {
      this._enqueue(msg); // also online when something is still waiting: a newer change must not overtake an older one
      this._flushQueue();
      return { queued: true };
    }
    try {
      return await conn.sendMessagePromise(msg);
    } catch (err) {
      if (queue && err && (err.code === 3 || err.code === "connection_lost" || err.message === "Connection lost")) {
        this._enqueue(msg);
        return { queued: true };
      }
      if (queue && err && NOT_READY.has(err.code)) {
        this._enqueue(msg);
        this._onReady(true);
        return { queued: true };
      }
      throw err;
    }
  }

  _enqueue(msg) {
    const queue = this._loadJSON(LS_QUEUE, []);
    queue.push(msg);
    localStorage.setItem(LS_QUEUE, JSON.stringify(queue));
    this.toggleAttribute("offline", true);
  }

  async _flushQueue() {
    if (this._flushing) return;
    let queue = this._loadJSON(LS_QUEUE, []);
    if (!queue.length || !this._online()) return;
    this._flushing = true;
    const notes = [];
    try {
      while (queue.length) {
        const msg = queue[0];
        try {
          const res = await this._hass.connection.sendMessagePromise(msg);
          if (res && res.stock_skipped && res.stock_skipped.length) notes.push(STRINGS.stockSkipped(res.stock_skipped.map((n) => this._labelOf(n))));
          for (const o of (res && res.outcomes) || []) if (o.status === "in_cart") notes.push(`${STRINGS.alreadyInCart}: ${this._labelOf(o.name)}`);
        } catch (err) {
          if (err && (err.code === 3 || err.message === "Connection lost" || NOT_READY.has(err.code))) break; // still offline
          notes.push(STRINGS.rejected(this._err(err)));
        }
        // read again: more changes may have arrived while sending (also from another card)
        queue = this._loadJSON(LS_QUEUE, []).filter((m) => m.client_op_id !== msg.client_op_id);
        localStorage.setItem(LS_QUEUE, JSON.stringify(queue));
      }
    } finally {
      this._flushing = false;
      if (!queue.length) {
        this._pending.clear();
        for (const key of [...this._stockLocal.keys()]) if (!this._stockBusy.has(key)) this._stockLocal.delete(key);
      }
      this.toggleAttribute("offline", queue.length > 0);
      this._render();
      if (notes.length) this._toastMsg(notes.join(" · "), { ms: 10000 });
    }
  }

  /* ---------------- data helpers */

  _loadJSON(key, fallback) {
    try { const v = localStorage.getItem(key); return v ? JSON.parse(v) : fallback; } catch (e) { return fallback; }
  }

  get _settings() {
    return (this._data && this._data.settings) || {};
  }

  _statusOf(item) {
    return this._pending.has(item.id) ? this._pending.get(item.id) : item.status;
  }

  _catMap() {
    const map = new Map();
    for (const c of (this._data && this._data.categories) || []) map.set(c.id, c);
    return map;
  }

  _productMap() {
    if (this._productCacheFor !== this._data) {
      this._productCache = new Map(((this._data && this._data.products) || []).map((p) => [p.id, p]));
      this._productCacheFor = this._data;
    }
    return this._productCache;
  }

  /* The name to show. The server always gets the original name (`name`) back, never the translation. */
  _label(obj) {
    return (obj.tr && obj.tr[LANG]) || obj.name;
  }

  _labelOf(name) {
    const product = ((this._data && this._data.products) || []).find((p) => p.name === name);
    return product ? this._label(product) : name;
  }

  _byLabel(a, b) {
    return this._label(a).localeCompare(this._label(b), LANG, { sensitivity: "base" });
  }

  _err(err) {
    const text = err && Object.hasOwn(STRINGS.errors, err.translation_key || "") ? STRINGS.errors[err.translation_key] : null;
    if (typeof text !== "function") return text || (err && err.message) || String(err);
    const params = { ...err.translation_placeholders };
    if (params.name) params.name = this._labelOf(params.name);
    return text(params);
  }

  _money(value) {
    const cur = this._settings.currency || "PLN";
    if (LANG !== "pl") {
      try { return new Intl.NumberFormat(LOCALE, { style: "currency", currency: cur, currencyDisplay: "narrowSymbol" }).format(value); }
      catch (e) { return `${new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value)} ${cur}`; }
    }
    const num = new Intl.NumberFormat("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
    return cur === "PLN" ? `${num} zł` : `${num} ${cur}`;
  }

  _num(value) {
    return LANG === "pl" ? String(value).replace(".", ",") : String(value);
  }

  /* Unit codes (szt, opak) are fixed in the data, only the label is translated. */
  _unit(unit) {
    return STRINGS.units[unit || "szt"] || unit || "szt";
  }

  _pricesOn() {
    return this._config.show_prices !== false && this._settings.show_prices !== false;
  }

  _daysAgo(iso) {
    if (!iso) return null;
    const then = new Date(iso);
    if (isNaN(then)) return null;
    const a = new Date(); a.setHours(0, 0, 0, 0);
    const b = new Date(then); b.setHours(0, 0, 0, 0);
    return Math.max(0, Math.round((a - b) / 86400000));
  }

  _itemValue(item) {
    // Prices are per piece, kg or litre, so g, dag and ml cannot be multiplied by them (same as core.item_value).
    if (!(Number(item.price_unit) > 0) || ["g", "dag", "ml"].includes(item.unit)) return null;
    return Number(item.price_unit) * Number(item.qty || 1);
  }

  /* ---------------- render */

  _render() {
    if (!this._data) return;
    this.setAttribute("catstyle", this._settings.category_style || "tinted");
    const stamp = this._data.now ? new Date(this._data.now) : null;
    this._offline.textContent = stamp && !isNaN(stamp)
      ? STRINGS.offlineSince(stamp.toLocaleString(LOCALE, { weekday: "short", hour: "2-digit", minute: "2-digit" }))
      : STRINGS.offline;
    const items = (this._data.items || []).concat(this._queuedItems());
    const todo = items.filter((i) => this._statusOf(i) === "todo");
    const bought = items.filter((i) => this._statusOf(i) === "bought");
    this._tabTodo.textContent = `${STRINGS.tabTodo} · ${todo.length}`;
    this._tabBought.textContent = `${STRINGS.tabBought} · ${bought.length}`;
    this._tabTodo.setAttribute("aria-selected", String(this._tab === "todo"));
    this._tabBought.setAttribute("aria-selected", String(this._tab === "bought"));
    const ai = this._data.ai || {};
    const onStock = this._tab === "stock";
    this._pasteBtn.style.display = onStock ? "none" : "";
    this._receiptBtn.style.display = ai.receipt && !onStock ? "" : "none";
    const placeholder = onStock ? STRINGS.stockAdd : STRINGS.addPlaceholder;
    this._input.placeholder = placeholder;
    this._input.setAttribute("aria-label", placeholder);
    const stock = this._stockList();
    this._tabStock.textContent = `${STRINGS.tabStock} · ${stock.filter((s) => s.low).length}`;
    this._tabStock.setAttribute("aria-selected", String(onStock));
    this._barFill.parentElement.style.display = onStock ? "none" : "";
    if (onStock) { this._renderStock(stock); return; }
    this._renderHeader(todo, bought);
    if (this._tab === "todo") this._renderTodo(todo, bought);
    else this._renderBought(bought);
  }

  /* Products added without a connection: visible at once (with the category from the catalog, if known) until they are sent. */
  _queuedItems() {
    const out = [];
    for (const msg of this._loadJSON(LS_QUEUE, [])) {
      if (msg.type !== "koszyk/item/add" || typeof msg.text !== "string") continue;
      (msg.from_catalog ? [msg.text] : msg.text.split(/[,;\n]+/)).map((s) => s.trim()).filter(Boolean).forEach((text, n) => {
        const key = msg.from_catalog ? normName(text) : normName(text.replace(/\S*\d\S*/g, " ").replace(/\b(szt|kg|dag|g|l|ml|opak|pcs?|packs?)\b\.?/gi, " "));
        const product = key && this._findProduct(key);
        out.push({
          id: `q_${msg.client_op_id}_${n}`, name: text, tr: msg.from_catalog && product ? product.tr : undefined, qty: null, unit: null, note: null, status: "todo", queued: true,
          category_id: product ? product.category_id : "inne", sort_key: Number.MAX_SAFE_INTEGER,
        });
      });
    }
    return out;
  }

  _renderHeader(todo, bought) {
    if (!this._data || this._tab === "stock") return;
    if (!todo) {
      const items = this._data.items || [];
      todo = items.filter((i) => this._statusOf(i) === "todo");
      bought = items.filter((i) => this._statusOf(i) === "bought");
    }
    const total = todo.length + bought.length;
    this._hdrCount.textContent = `${bought.length} ${STRINGS.ofTotal} ${total}`;
    this._barFill.style.width = total ? `${(bought.length / total) * 100}%` : "0";
    const cartVals = bought.map((i) => this._itemValue(i)).filter((v) => v !== null);
    const allVals = todo.concat(bought).map((i) => this._itemValue(i)).filter((v) => v !== null);
    if (!this._pricesOn() || !allVals.length) {
      this._hdrSum.textContent = "";
      return;
    }
    const cart = cartVals.reduce((a, b) => a + b, 0);
    const est = allVals.reduce((a, b) => a + b, 0);
    let text = `${STRINGS.cart} ${this._money(cart)} · ≈ ${this._money(est)}`;
    if (this._showCoverage) text += ` (${allVals.length}/${total} ${STRINGS.withPrice})`;
    this._hdrSum.textContent = text;
  }

  _sortItems(list) {
    const mode = this._settings.sort_within_category || "alpha";
    return list.slice().sort((a, b) =>
      mode === "added" ? (a.sort_key || 0) - (b.sort_key || 0) : this._byLabel(a, b));
  }

  _renderTodo(todo, bought) {
    const cats = this._catMap();
    const byCat = new Map();
    for (const item of todo.concat(bought)) {
      const cid = cats.has(item.category_id) ? item.category_id : "inne";
      if (!byCat.has(cid)) byCat.set(cid, { todo: [], bought: [] });
      byCat.get(cid)[this._statusOf(item) === "bought" ? "bought" : "todo"].push(item);
    }
    const ordered = [...cats.values()].sort((a, b) => (a.order || 0) - (b.order || 0));
    const nodes = [];
    const doneNames = [];
    const used = new Set();
    for (const cat of ordered) {
      const group = byCat.get(cat.id);
      if (!group) continue;
      if (!group.todo.length) {
        if (group.bought.length) doneNames.push(this._label(cat));
        continue;
      }
      const block = this._catBlock(cat, group.bought.length, group.todo.length + group.bought.length);
      const rowNodes = this._sortItems(group.todo).map((item) => { used.add(item.id); return this._row(item); });
      this._reconcile(block._rows, rowNodes);
      nodes.push(block);
    }
    if (!todo.length) {
      nodes.length = 0;
      nodes.push(this._emptyTodo());
    } else if (doneNames.length && this._config.collapse_done !== false) {
      nodes.push(h("div", { class: "donecats" }, icon("mdi:check-circle"), h("span", { text: `${STRINGS.done}: ${doneNames.join(", ")}` })));
    }
    this._reconcile(this._list, nodes);
    this._gc(used);
  }

  _renderBought(bought) {
    const sorted = bought.slice().sort((a, b) => String(b.bought_at || "").localeCompare(String(a.bought_at || "")));
    const used = new Set();
    const nodes = sorted.map((item) => { used.add(item.id); return this._row(item); });
    if (!sorted.length) nodes.push(h("div", { class: "empty" }, h("div", { class: "big", text: STRINGS.emptyBought }), h("div", { class: "col" },
      h("button", { class: "btn", type: "button", onclick: () => this._openHistory({ onBack: null }) }, icon("mdi:history"), h("span", { text: STRINGS.history })))));
    else {
      const priced = sorted.map((i) => this._itemValue(i)).filter((v) => v !== null);
      const sum = priced.reduce((a, b) => a + b, 0);
      const label = this._pricesOn() ? `${STRINGS.total}: ${this._money(sum)} (${priced.length}/${sorted.length} ${STRINGS.withPrice})` : "";
      nodes.push(h("div", { class: "foot" }, h("span", { class: "sum", text: label }),
        h("button", { class: "btn fill", type: "button", onclick: () => this._openFinish() }, icon("mdi:cart-check"), h("span", { text: STRINGS.finish }))));
    }
    this._reconcile(this._list, nodes);
    this._gc(used);
  }

  _emptyTodo() {
    return h("div", { class: "empty" },
      h("div", { class: "col" },
        h("button", { class: "btn fill", type: "button", onclick: () => this._openImport("") }, icon("mdi:clipboard-text-outline"), h("span", { text: STRINGS.emptyTodoButton })),
        h("button", { class: "btn", type: "button", onclick: () => this._openCreate() }, icon("mdi:cart-plus"), h("span", { text: STRINGS.createButton }))),
      h("div", { text: STRINGS.emptyTodoHint }));
  }

  /* ---------------- home stock */

  /* Stock from the server + changes not confirmed yet (offline or on the way). */
  _stockList() {
    const map = new Map();
    const names = new Set();
    for (const p of (this._data && this._data.products) || []) {
      if (!p.stock) continue;
      map.set(p.id, { key: p.id, product_id: p.id, name: p.name, tr: p.tr, ...p.stock });
      names.add(normName(p.name));
    }
    for (const [key, local] of this._stockLocal) {
      if (local === null) map.delete(key);
      else if (!key.startsWith("q:")) map.set(key, { check: false, tr: (this._productMap().get(key) || {}).tr, ...(map.get(key) || {}), ...local, key, product_id: key, local: true });
      else if (!names.has(key.slice(2))) map.set(key, { ...local, key, local: true });
    }
    const list = [...map.values()];
    for (const s of list) s.low = Number(s.qty) < Number(s.min);
    return list.sort((a, b) => this._byLabel(a, b));
  }

  _applyStock(msg) {
    const key = msg.product_id || `q:${normName(msg.name)}`;
    const current = this._stockList().find((s) => s.key === key);
    if (msg.type === "koszyk/stock/remove") { this._stockLocal.set(key, null); return key; }
    const product = this._productMap().get(msg.product_id);
    const name = (product && product.name) || msg.name || (current && current.name) || "";
    if (msg.type === "koszyk/stock/set") {
      const old = current || { qty: 0, unit: "szt", min: 0 };
      this._stockLocal.set(key, { name, qty: msg.qty ?? old.qty, unit: msg.unit ?? old.unit, min: msg.min ?? old.min });
    }
    else if (current) {
      const qty = Math.round(Math.max(0, Number(current.qty) + msg.delta) * 1000) / 1000;
      this._stockLocal.set(key, { name, qty, unit: current.unit, min: current.min });
    }
    return key;
  }

  /* Stock change: at once on the screen, to the server in the background or through the queue. */
  async _stockOp(type, payload) {
    const key = this._applyStock({ type, ...payload });
    this._stockBusy.set(key, (this._stockBusy.get(key) || 0) + 1);
    this._render();
    let queued = false;
    try {
      const res = await this._call(type, payload, { queue: true });
      queued = !!res.queued;
      return res;
    } finally {
      const left = this._stockBusy.get(key) - 1;
      if (left) this._stockBusy.set(key, left);
      else this._stockBusy.delete(key);
      if (!left && !queued && !this._loadJSON(LS_QUEUE, []).length) this._stockLocal.delete(key);
      this._render();
    }
  }

  _stockRef(entry) {
    return entry.product_id ? { product_id: entry.product_id } : { name: entry.name };
  }

  async _stockStep(key, direction) {
    const list = this._stockList();
    const entry = list.find((s) => s.key === key);
    if (!entry || (direction < 0 && Number(entry.qty) <= 0)) return;
    if (!this._stockHeld) this._stockHeld = new Map(list.map((s) => [s.key, s.low]));
    clearTimeout(this._stockHoldTimer);
    this._stockHoldTimer = setTimeout(() => { this._stockHeld = null; this._render(); }, STOCK_HOLD_MS);
    try {
      await this._stockOp("koszyk/stock/adjust", { ...this._stockRef(entry), delta: direction * (STOCK_STEP[entry.unit] || 1) });
    } catch (err) { this._toastMsg(`${STRINGS.error}: ${this._err(err)}`); }
  }

  _amount(qty, unit) {
    return `${this._num(qty)} ${this._unit(unit)}`;
  }

  _stockSub(entry) {
    const parts = [STRINGS.stockMin(this._num(entry.min))];
    if (entry.check) parts.push(STRINGS.stockCheck);
    if (entry.low) {
      const norm = normName(entry.name);
      const mine = (this._data.items || []).filter((i) => i.product_id === entry.product_id || normName(i.name) === norm);
      const todo = mine.find((i) => this._statusOf(i) === "todo");
      if (todo) parts.push(STRINGS.stockOnList(todo.qty ? this._amount(todo.qty, todo.unit) : ""));
      else if (mine.length) parts.push(STRINGS.inCart);
      else parts.push(entry.local ? STRINGS.stockAfterSync : STRINGS.stockNotOnList);
    }
    return parts.join(" · ");
  }

  _stockRow(entry) {
    let row = this._stockRows.get(entry.key);
    if (!row) {
      row = h("div", { class: "st", "data-stock": entry.key });
      row._name = h("span", { class: "nm" });
      row._sub = h("span", { class: "sub" });
      row._qty = h("b");
      row._less = h("button", { class: "step", type: "button", "data-step": "-1", text: "−" });
      row._more = h("button", { class: "step", type: "button", "data-step": "1", text: "+" });
      row.append(h("button", { class: "txt", type: "button" }, row._name, row._sub), row._less, row._qty, row._more);
      this._stockRows.set(entry.key, row);
    }
    row._name.textContent = this._label(entry);
    row._sub.textContent = this._stockSub(entry);
    row._sub.classList.toggle("warnc", entry.low || !!entry.check);
    row._qty.textContent = this._amount(entry.qty, entry.unit);
    row._less.setAttribute("aria-label", `${STRINGS.less}: ${this._label(entry)}`);
    row._more.setAttribute("aria-label", `${STRINGS.plus}: ${this._label(entry)}`);
    return row;
  }

  _renderStock(stock) {
    this._hdrCount.textContent = STRINGS.stockCount(stock.length);
    this._hdrSum.textContent = STRINGS.stockLowCount(stock.filter((s) => s.low).length);
    const nodes = [];
    for (const [low, title, iconName, hue] of [[true, STRINGS.stockLow, "mdi:alert-outline", 38], [false, STRINGS.stockOk, "mdi:check", 130]]) {
      const entries = stock.filter((s) => (this._stockHeld && this._stockHeld.has(s.key) ? this._stockHeld.get(s.key) : s.low) === low);
      if (!entries.length) continue;
      let block = this._stockBlocks[low];
      if (!block) {
        block = h("div", { class: "cat", role: "group", "aria-label": title });
        block.style.setProperty("--cat-h", String(hue));
        block._count = h("span", { class: "prog" });
        block._rows = h("div");
        block.append(h("div", { class: "cat-h stock-h" }, icon(iconName), h("span", { text: title }), block._count), block._rows);
        this._stockBlocks[low] = block;
      }
      block._count.textContent = String(entries.length);
      this._reconcile(block._rows, entries.map((s) => this._stockRow(s)));
      nodes.push(block);
    }
    if (!stock.length) nodes.push(h("div", { class: "empty" }, h("div", { class: "big", text: STRINGS.stockEmpty }), h("div", { text: STRINGS.stockEmptyHint })));
    this._reconcile(this._list, nodes);
    const keys = new Set(stock.map((s) => s.key));
    for (const key of [...this._stockRows.keys()]) if (!keys.has(key)) this._stockRows.delete(key);
  }

  /* `name` from the bottom field: existing stock opens for editing, another product is added. */
  _openStockByName(name) {
    const norm = normName(name);
    if (!norm) return;
    const product = this._findProduct(norm);
    const entry = this._stockList().find((s) => (product ? s.key === product.id : normName(s.name) === norm));
    this._openStock(entry || { name: product ? product.name : name.trim(), tr: product && product.tr, product_id: product && product.id, unit: product && product.default_unit, isNew: true });
  }

  _openStock(entry) {
    const qty = h("input", { value: entry.isNew ? "" : this._num(entry.qty), inputMode: "decimal", placeholder: "0" });
    const unit = this._unitSelect(entry.unit || "szt");
    unit.querySelector('option[value=""]').remove();
    const min = h("input", { value: entry.isNew ? "1" : this._num(entry.min), inputMode: "decimal" });
    const err = h("div", { class: "inline-err", role: "alert" });
    const body = [
      h("div", { class: "two" }, h("label", { class: "field" }, h("span", { text: STRINGS.stockHave }), qty), h("label", { class: "field" }, h("span", { text: STRINGS.unit }), unit)),
      h("label", { class: "field" }, h("span", { text: STRINGS.stockMinLabel }), min),
      err, h("div", { class: "notice", text: STRINGS.stockHint }),
    ];
    const save = h("button", { class: "btn fill", type: "button", text: STRINGS.save });
    const del = entry.isNew ? null : h("button", { class: "btn", type: "button", text: STRINGS.stockRemove });
    this._openSheet(this._label(entry), body, [del, h("span", { class: "grow" }), save]);
    if (entry.isNew) qty.focus();
    save.addEventListener("click", async () => {
      const q = parseAmount(qty.value), m = parseAmount(min.value);
      if (q === undefined || m === undefined) { err.textContent = STRINGS.badNumber; return; }
      // only the changed fields: raising the minimum alone must not revert a level changed by someone else in the meantime
      const fields = {};
      if (entry.isNew || entry.check || (q || 0) !== Number(entry.qty)) fields.qty = q || 0;
      if (entry.isNew || unit.value !== entry.unit) fields.unit = unit.value;
      if (entry.isNew || (m || 0) !== Number(entry.min)) fields.min = m || 0;
      if (!Object.keys(fields).length) { this._closeSheet(); return; }
      save.disabled = true;
      try {
        await this._stockOp("koszyk/stock/set", { ...this._stockRef(entry), ...fields });
        this._closeSheet();
      } catch (e) { save.disabled = false; err.textContent = `${STRINGS.error}: ${this._err(e)}`; }
    });
    if (del) del.addEventListener("click", async () => {
      this._closeSheet();
      try {
        const res = await this._stockOp("koszyk/stock/remove", this._stockRef(entry));
        this._toastMsg(`${STRINGS.stockRemoved}: ${this._label(entry)}`, { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null });
      } catch (e) { this._toastMsg(`${STRINGS.error}: ${this._err(e)}`); }
    });
  }

  /* ---------------- product list */

  _findProduct(norm) {
    const products = (this._data && this._data.products) || [];
    return products.find((p) => normName(p.name) === norm) || products.find((p) => (p.aliases || []).some((a) => normName(a) === norm))
      || products.find((p) => Object.values(p.tr || {}).some((t) => normName(t) === norm)) || null; // "milk" is the existing "mleko"
  }

  /* Products from the server + changes waiting in the offline queue. */
  _productsView() {
    const map = new Map(((this._data && this._data.products) || []).map((p) => [p.id, { ...p }]));
    for (const msg of this._loadJSON(LS_QUEUE, [])) {
      if (!msg.type.startsWith("koszyk/product/")) continue;
      if (msg.type === "koszyk/product/delete") { map.delete(msg.product_id); continue; }
      const id = msg.product_id || msg.client_op_id;
      const p = map.get(id) || { id, isQueued: true, category_id: "inne", times_bought: 0, last_price: null };
      if (msg.name !== undefined) { p.name = msg.name; p.tr = undefined; }
      if (msg.category_id !== undefined) p.category_id = msg.category_id;
      if (msg.unit !== undefined) p.default_unit = msg.unit;
      if (msg.price !== undefined) p.last_price = msg.price;
      if (p.name) map.set(id, p);
    }
    return [...map.values()].sort((a, b) => this._byLabel(a, b));
  }

  _openProducts() {
    const all = this._productsView();
    const cats = this._catMap();
    const canEdit = !!(this._data && this._data.can_edit_products);
    const filter = this._prodFilter;
    const search = h("input", { class: "inp", value: filter.query, placeholder: STRINGS.productsSearch, "aria-label": STRINGS.productsSearch, autocomplete: "off" });
    const select = this._categorySelect(filter.category);
    select.prepend(h("option", { value: "", text: STRINGS.allCategories, selected: !filter.category }));
    const box = h("div");
    const draw = () => {
      filter.query = search.value;
      filter.category = select.value;
      const q = normName(filter.query);
      const found = all.filter((p) => (!filter.category || p.category_id === filter.category)
        && (!q || normName(p.name).includes(q) || normName(this._label(p)).includes(q) || (p.aliases || []).some((a) => normName(a).includes(q))));
      box.replaceChildren(...(found.length ? found.map((p) => {
        const has = p.last_price !== null && p.last_price !== undefined;
        const sub = [this._label(cats.get(p.category_id) || { name: p.category_id }), p.isQueued ? STRINGS.queuedBadge : STRINGS.productBought(p.times_bought)].join(" · ");
        return h("button", { class: "pr", type: "button", disabled: !!p.isQueued, onclick: () => this._openProduct(p) },
          h("span", { class: "txt" }, h("span", { text: this._label(p) }), h("span", { class: "sub", text: sub })),
          h("span", { class: "v", text: has ? this._money(p.last_price) : "—" }), icon("mdi:chevron-right"));
      }) : [h("div", { class: "empty", text: STRINGS.productsNone })]));
    };
    search.addEventListener("input", draw);
    select.addEventListener("change", draw);
    draw();
    const footer = canEdit
      ? [h("span", { class: "grow" }), h("button", { class: "btn fill", type: "button", onclick: () => this._openProduct(null) }, icon("mdi:plus"), h("span", { text: STRINGS.productAdd }))]
      : [h("span", { class: "grow", text: STRINGS.productsReadOnly })];
    this._openSheet(`${STRINGS.products} · ${all.length}`, [h("div", { class: "srow" }, search, select), box], footer, { onBack: () => this._openMenu() });
  }

  _openProduct(product) {
    const canEdit = !!(this._data && this._data.can_edit_products);
    const old = product || { name: product === null ? this._prodFilter.query.trim() : "", category_id: "", default_unit: null, last_price: null };
    const hasPrice = old.last_price !== null && old.last_price !== undefined;
    const label = this._label(old);
    const name = h("input", { value: label, disabled: !canEdit, maxlength: "100" });
    const cat = this._categorySelect(old.category_id);
    if (!product) cat.prepend(h("option", { value: "", text: STRINGS.autoCategory, selected: true }));
    const unit = this._unitSelect(old.default_unit);
    cat.disabled = unit.disabled = !canEdit;
    const price = h("input", { value: hasPrice ? this._num(old.last_price) : "", inputMode: "decimal", disabled: !canEdit });
    const err = h("div", { class: "inline-err", role: "alert" });
    const history = h("div");
    const body = [
      h("label", { class: "field" }, h("span", { text: STRINGS.name }), name),
      h("label", { class: "field" }, h("span", { text: STRINGS.category }), cat),
      h("div", { class: "two" }, h("label", { class: "field" }, h("span", { text: STRINGS.unit }), unit), h("label", { class: "field" }, h("span", { text: STRINGS.priceUnit }), price)),
      err, product ? h("div", { class: "sect", text: STRINGS.priceHistory }) : null, history,
    ];
    const back = () => this._openProducts();
    const save = h("button", { class: "btn fill", type: "button", text: STRINGS.save });
    const del = h("button", { class: "btn", type: "button", text: STRINGS.remove });
    this._openSheet(!product ? STRINGS.productNew : canEdit ? STRINGS.editTitle : STRINGS.productView, body,
      canEdit ? [product ? del : null, h("span", { class: "grow" }), save] : null, { onBack: back });
    if (product) this._loadPrices(product.id, history);
    const send = async (button, type, payload, done) => {
      button.disabled = true;
      err.textContent = "";
      try {
        const res = await this._call(type, payload, { queue: true });
        back();
        done(res);
      } catch (e) { button.disabled = false; err.textContent = `${STRINGS.error}: ${this._err(e)}`; }
    };
    save.addEventListener("click", () => {
      const fields = {};
      const n = name.value.trim().replace(/\s+/g, " ");
      if (!normName(n)) { err.textContent = STRINGS.nameRequired; return; }
      const pv = parseAmount(price.value);
      if (pv === undefined) { err.textContent = STRINGS.badNumber; return; }
      if (!product || n !== label) fields.name = n;
      if (cat.value && cat.value !== old.category_id) fields.category_id = cat.value;
      if ((unit.value || null) !== (old.default_unit || null)) fields.unit = unit.value || null;
      if (pv !== (old.last_price ?? null)) fields.price = pv;
      if (!Object.keys(fields).length) { back(); return; }
      if (!product) this._prodFilter = { query: "", category: "" };
      send(save, product ? "koszyk/product/update" : "koszyk/product/add", product ? { product_id: product.id, ...fields } : fields,
        (res) => this._toastMsg(res.queued ? STRINGS.waiting : STRINGS.saved));
    });
    del.addEventListener("click", () => send(del, "koszyk/product/delete", { product_id: product.id }, (res) => {
      this._closeSheet(); // "Undo" is under the sheet
      this._toastMsg(res.queued ? STRINGS.waiting : `${STRINGS.removedToast}: ${label}`,
        { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null, ms: 8000 });
    }));
  }

  _date(iso) {
    const date = new Date(`${iso}T12:00:00`);
    return LANG === "pl" || isNaN(date) ? String(iso || "").split("-").reverse().join(".") : date.toLocaleDateString(LOCALE, { day: "numeric", month: "short", year: "numeric" });
  }

  async _loadPrices(productId, box) {
    const note = (text) => box.replaceChildren(h("div", { class: "notice", text }));
    if (!this._online()) { note(STRINGS.priceHistoryOffline); return; }
    try {
      const { prices } = await this._call("koszyk/product/prices", { product_id: productId });
      if (!prices.length) { note(STRINGS.priceHistoryNone); return; }
      box.replaceChildren(...prices.map((p) => h("div", { class: "pr" },
        h("span", { class: "txt", text: [this._date(p.date), p.store].filter(Boolean).join(" · ") }),
        h("span", { class: "v", text: this._money(p.price_unit) }))));
    } catch (e) { note(STRINGS.priceHistoryOffline); }
  }

  /* ---------------- shopping history (read only) */

  /* Loads data into a sheet that is already open. A sheet closed in the meantime is simply not shown. */
  async _loadInto(box, type, payload, draw) {
    const note = (text) => box.replaceChildren(h("div", { class: "notice", text }));
    if (!this._online()) { note(STRINGS.historyOffline); return; }
    note(STRINGS.loading);
    try { draw(await this._call(type, payload)); }
    catch (e) { note(this._online() ? `${STRINGS.error}: ${this._err(e)}` : STRINGS.historyOffline); }
  }

  _tripTotal(trip) {
    if (trip.total === null) return "—";
    return (trip.total_source === "estimate" ? "≈ " : "") + this._money(trip.total);
  }

  _tripTime(date) {
    return date.toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" });
  }

  _tripWhen(date) {
    const day = LANG === "pl"
      ? `${date.toLocaleDateString(LOCALE, { weekday: "short" })} ${date.getDate()}.${String(date.getMonth() + 1).padStart(2, "0")}`
      : date.toLocaleDateString(LOCALE, { weekday: "short", day: "numeric", month: "short" });
    return `${day}, ${this._tripTime(date)}`;
  }

  /* `saved`: the list and scroll position from before the trip was opened, so that "Back" returns to the same place. */
  _openHistory({ onBack, saved = null }) {
    const box = h("div");
    const sheet = this._openSheet(STRINGS.history, [box], null, { onBack });
    const body = sheet.querySelector(".sheet-b");
    const draw = ({ trips }) => {
      if (!trips.length) { box.replaceChildren(h("div", { class: "empty", text: STRINGS.historyNone })); return; }
      const months = new Map();
      for (const trip of trips) {
        const name = new Date(trip.finished_at).toLocaleDateString(LOCALE, { month: "long", year: "numeric" });
        if (!months.has(name)) months.set(name, []);
        months.get(name).push(trip);
      }
      box.replaceChildren(...[...months].flatMap(([name, list]) => {
        const known = list.filter((t) => t.total !== null);
        const exact = list.every((t) => t.total_source === "receipt");
        const sum = known.reduce((a, t) => a + t.total, 0);
        const info = [STRINGS.trips(list.length), this._pricesOn() && known.length ? (exact ? "" : "≈ ") + this._money(sum) : null];
        return [
          h("div", { class: "sect" }, h("span", { text: name[0].toUpperCase() + name.slice(1) }), h("span", { text: info.filter(Boolean).join(" · ") })),
          ...list.map((trip) => h("button", { class: "pr", type: "button",
            onclick: () => this._openTrip(trip, (top) => this._openHistory({ onBack, saved: { trips, top } })) },
            h("span", { class: "txt" }, h("span", { text: trip.store || STRINGS.tripNoStore }),
              h("span", { class: "sub", text: `${this._tripWhen(new Date(trip.finished_at))} · ${STRINGS.stockCount(trip.count)}` })),
            this._pricesOn() ? h("span", { class: "v", text: this._tripTotal(trip) }) : null, icon("mdi:chevron-right"))),
        ];
      }), h("div", { class: "notice", text: this._pricesOn() ? STRINGS.historyHint : STRINGS.historyHintNoPrices }));
    };
    if (!saved) { this._loadInto(box, "koszyk/trips", {}, draw); return; }
    draw(saved);
    body.scrollTop = saved.top;
  }

  _openTrip(summary, back) {
    const date = new Date(summary.finished_at);
    const day = [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
    const top = this._sheet ? this._sheet.querySelector(".sheet-b").scrollTop : 0;
    const box = h("div");
    this._openSheet(`${summary.store || STRINGS.tripNoStore} · ${this._date(day)}`, [box], null, { onBack: () => back(top) });
    this._loadInto(box, "koszyk/trip", { trip_id: summary.id }, ({ trip }) => {
      const prices = this._pricesOn();
      const estimate = trip.total_source === "estimate";
      const count = prices && estimate ? STRINGS.tripPriced(trip.priced, trip.count) : STRINGS.stockCount(trip.count);
      const label = { receipt: STRINGS.tripReceipt, estimate: STRINGS.tripEstimate }[trip.total_source] || STRINGS.tripNoPrices;
      box.replaceChildren(
        prices ? h("div", { class: "total" }, h("span", { class: "txt" }, h("span", { text: label }), h("span", { class: "sub", text: `${count} · ${this._tripTime(date)}` })), h("b", { text: this._tripTotal(trip) }))
          : h("div", { class: "notice", text: `${count} · ${this._tripTime(date)}` }),
        ...trip.lines.map((line) => h("div", { class: "pr" },
          h("span", { class: "txt" }, h("span", { text: this._label(line) }), line.qty === null ? null : h("span", { class: "sub", text: this._amount(line.qty, line.unit) })),
          prices ? h("span", { class: "v", text: line.value === null ? "—" : this._money(line.value) }) : null)),
        ...(prices && trip.total_source === "receipt" ? [h("div", { class: "notice", text: STRINGS.tripReceiptHint })] : []));
    });
  }

  _showEmptyError(message) {
    this._reconcile(this._list, [h("div", { class: "empty", text: `${STRINGS.error}: ${message}` })]);
  }

  /* Inserts `nodes` as children of `parent` in the given order, moving only what is necessary. */
  _reconcile(parent, nodes) {
    let cursor = parent.firstChild;
    for (const node of nodes) {
      if (node === cursor) { cursor = cursor.nextSibling; continue; }
      parent.insertBefore(node, cursor);
    }
    while (cursor) { const next = cursor.nextSibling; parent.removeChild(cursor); cursor = next; }
  }

  _gc(used) {
    for (const id of [...this._rows.keys()]) if (!used.has(id) && !this._list.contains(this._rows.get(id))) this._rows.delete(id);
  }

  _catBlock(cat, boughtCount, totalCount) {
    let block = this._cats.get(cat.id);
    if (!block) {
      const chev = icon("mdi:chevron-down", "chev");
      block = h("div", { class: "cat", role: "group" });
      block.style.setProperty("--cat-h", String(categoryHue(cat.id)));
      if (cat.id === "inne") block.style.setProperty("--cat-s", "0%");
      block._icon = icon(cat.icon || "mdi:tag-outline");
      block._name = h("span");
      block._prog = h("span", { class: "prog" });
      block._head = h("div", { class: "cat-h", "data-cat": cat.id, role: "button", tabindex: "0" }, block._icon, block._name, block._prog, chev);
      block._rows = h("div", { class: "rows" });
      block.append(block._head, block._rows);
      this._cats.set(cat.id, block);
    }
    if (block._icon.getAttribute("icon") !== (cat.icon || "mdi:tag-outline")) block._icon.setAttribute("icon", cat.icon || "mdi:tag-outline");
    block._name.textContent = this._label(cat);
    block._prog.textContent = `${boughtCount}/${totalCount}`;
    block.classList.toggle("collapsed", this._collapsed.has(cat.id));
    block._head.setAttribute("aria-expanded", String(!this._collapsed.has(cat.id)));
    return block;
  }

  _row(item) {
    let row = this._rows.get(item.id);
    const status = this._statusOf(item);
    const product = this._productMap().get(item.product_id);
    const days = product && product.last_bought_at ? this._daysAgo(product.last_bought_at) : null;
    const recentDays = Number(this._settings.recent_badge_days ?? 3);
    const isNew = this._newIds.has(item.id) && Date.now() - this._newIds.get(item.id) < 10000;
    const value = this._pricesOn() ? this._itemValue(item) : null;
    const sig = JSON.stringify([this._label(item), item.qty, item.unit, item.note, status, item.price_unit, item.price_source,
      item.ai_pending, days !== null && days < recentDays ? days : null, isNew, value !== null, this._settings.currency, this._tab, !!item.queued]);
    if (row && row._sig === sig) return row;
    if (!row) {
      row = h("div", { class: "row", role: "checkbox", tabindex: "0" });
      row.dataset.id = item.id;
      this._rows.set(item.id, row);
    }
    row._sig = sig;
    row.classList.toggle("bought", status === "bought");
    row.setAttribute("aria-checked", String(status === "bought"));
    row.setAttribute("aria-label", this._label(item));
    const main = h("span", { class: "main" }, h("span", { class: "name", text: this._label(item) }));
    if (item.qty !== null && item.qty !== undefined) main.append(h("span", { class: "meta", text: this._amount(item.qty, item.unit) }));
    if (item.note) main.append(h("span", { class: "note", text: item.note }));
    row.classList.toggle("queued", !!item.queued);
    if (item.queued) main.append(h("span", { class: "badge new", text: STRINGS.queuedBadge }));
    else if (isNew) main.append(h("span", { class: "badge new", text: STRINGS.newBadge }));
    else if (days !== null && days < recentDays && status === "todo") main.append(h("span", { class: "badge", text: STRINGS.boughtAgo(days) }));
    const children = [h("span", { class: "chk", "aria-hidden": "true" }), main];
    if (item.ai_pending) children.push(Object.assign(icon("mdi:creation", "ai"), { title: STRINGS.aiPending }));
    const price = h("span", { class: "price" + (item.price_source === "history" ? " hist" : ""), "data-price": "1" });
    if (value !== null) price.textContent = this._money(value).replace(/^zł\s?|\s?zł$/, "");
    if (this._pricesOn() && (value !== null || status === "bought")) children.push(price);
    if (status === "bought" && value === null && this._pricesOn()) price.textContent = "—";
    if (!item.queued) children.push(h("button", { class: "pencil", type: "button", "aria-label": STRINGS.editTitle, "data-edit": "1" }, icon("mdi:pencil-outline")));
    row.replaceChildren(...children);
    return row;
  }

  /* ---------------- list events */

  _onListClick(ev) {
    const stockRow = ev.target.closest(".st");
    if (stockRow) {
      const key = stockRow.dataset.stock;
      const step = ev.target.closest("[data-step]");
      if (step) { this._stockStep(key, Number(step.dataset.step)); return; }
      const entry = this._stockList().find((s) => s.key === key);
      if (entry && ev.target.closest(".txt")) this._openStock(entry);
      return;
    }
    const head = ev.target.closest(".cat-h[data-cat]");
    if (head) { this._toggleCollapse(head.dataset.cat); return; }
    const row = ev.target.closest(".row");
    if (!row) return;
    const id = row.dataset.id;
    if (ev.target.closest("[data-edit]")) { this._openEdit(id); return; }
    if (ev.target.closest("[data-price]") && row.classList.contains("bought") && this._tab === "bought") { this._editPrice(row, id); return; }
    if (ev.target.closest("input")) return;
    this._toggle(id);
  }

  _onPointerDown(ev) {
    const row = ev.target.closest(".row");
    if (!row || ev.button > 0) return;
    this._clearLong();
    this._long = { id: row.dataset.id, x: ev.clientX, y: ev.clientY,
      timer: setTimeout(() => {
        this._long = null;
        this._swallowNextClick();
        if (navigator.vibrate) navigator.vibrate(10);
        this._openEdit(row.dataset.id);
      }, 450) };
  }

  /* After a long press the browser sends a "click" to whatever is under the finger, and that is already the edit
     sheet (a field, a select or the backdrop). The first such click is swallowed. */
  _swallowNextClick() {
    const root = this.shadowRoot;
    const swallow = (ev) => { ev.stopPropagation(); ev.preventDefault(); clearTimeout(timer); };
    const timer = setTimeout(() => root.removeEventListener("click", swallow, true), 1000);
    root.addEventListener("click", swallow, { capture: true, once: true });
  }

  _onPointerMove(ev) {
    if (this._long && Math.hypot(ev.clientX - this._long.x, ev.clientY - this._long.y) > 10) this._clearLong();
  }

  _clearLong() {
    if (this._long) { clearTimeout(this._long.timer); this._long = null; }
  }

  _toggleCollapse(cid) {
    if (this._collapsed.has(cid)) this._collapsed.delete(cid); else this._collapsed.add(cid);
    localStorage.setItem(LS_COLLAPSED, JSON.stringify([...this._collapsed]));
    this._render();
  }

  _setTab(tab) {
    if (this._tab === tab) return;
    this._tab = tab;
    this._stockHeld = null;
    this._list.scrollTop = 0;
    this._render();
  }

  async _toggle(id) {
    const item = (this._data.items || []).find((i) => i.id === id);
    if (!item) return;
    const next = this._statusOf(item) === "bought" ? "todo" : "bought";
    this._pending.set(id, next); // optimistic
    this._render();
    const askPrice = next === "bought" && this._settings.ask_price_on_buy && this._pricesOn();
    try {
      // explicit state instead of a toggle: the offline queue does not revert a purchase made by another person
      const res = await this._call("koszyk/item/set_status", { item_id: id, bought: next === "bought" }, { queue: true });
      if (!res.queued) this._pending.delete(id);
      const label = next === "bought" ? STRINGS.boughtToast : STRINGS.unboughtToast;
      this._toastMsg(`${label}: ${this._label(item)}`, {
        action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null,
        priceFor: askPrice ? id : null,
        ms: askPrice ? 10000 : 5000,
      });
    } catch (err) {
      this._pending.delete(id);
      this._toastMsg(`${STRINGS.error}: ${this._err(err)}`);
    }
    this._render();
  }

  async _undo(token) {
    try { await this._call("koszyk/undo", { token }, { queue: true }); } catch (err) { this._toastMsg(`${STRINGS.error}: ${this._err(err)}`); }
  }

  _editPrice(row, id) {
    const item = (this._data.items || []).find((i) => i.id === id);
    const cell = row.querySelector("[data-price]");
    if (!item || !cell || cell.querySelector("input")) return;
    const input = h("input", { type: "text", inputMode: "decimal", placeholder: STRINGS.pricePlaceholder,
      value: item.price_unit !== null && item.price_unit !== undefined ? this._num(item.price_unit) : "", "aria-label": STRINGS.priceUnit });
    const save = async () => {
      const raw = input.value.trim().replace(",", ".");
      row._sig = null;
      if (raw === "" && (item.price_unit === null || item.price_unit === undefined)) { this._render(); return; }
      const value = raw === "" ? null : Number(raw);
      if (value !== null && (isNaN(value) || value < 0)) { this._render(); return; }
      try { await this._call("koszyk/item/update", { item_id: id, price_unit: value }, { queue: true }); }
      catch (err) { this._toastMsg(`${STRINGS.error}: ${this._err(err)}`); }
    };
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); input.blur(); } if (ev.key === "Escape") { row._sig = null; this._render(); } });
    input.addEventListener("blur", save, { once: true });
    input.addEventListener("click", (ev) => ev.stopPropagation());
    cell.replaceChildren(input);
    input.focus();
    input.select();
  }

  /* ---------------- adding */

  _onInputKey(ev) {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      if (!this._acItems.length) return;
      ev.preventDefault();
      const n = this._acItems.length;
      // the suggestion list is above the field: the up arrow goes "further" from the field
      const step = ev.key === "ArrowUp" ? 1 : -1;
      this._acIndex = this._acIndex < 0 ? (step > 0 ? 0 : n - 1) : (this._acIndex + step + n) % n;
      this._renderAutocomplete();
      return;
    }
    if (ev.key === "Escape") { this._closeAutocomplete(); return; }
    if (ev.key !== "Enter" || ev.isComposing) return;
    ev.preventDefault();
    if (this._acIndex >= 0 && this._acItems[this._acIndex]) { this._pickAutocomplete(this._acIndex); return; }
    const text = this._input.value.trim();
    if (!text) return;
    this._input.value = "";
    this._closeAutocomplete();
    if (this._tab === "stock") { this._openStockByName(text); return; }
    this._input.focus();
    this._add(text, false);
  }

  _onPaste(ev) {
    const text = (ev.clipboardData || window.clipboardData).getData("text");
    if (text && /\r?\n/.test(text.trim())) {
      ev.preventDefault();
      this._openImport(text);
    }
  }

  async _add(text, fromCatalog, force = false) {
    try {
      const res = await this._call("koszyk/item/add", { text, from_catalog: fromCatalog, force }, { queue: true });
      if (res.queued) {
        if (this._tab !== "todo") this._setTab("todo");
        this._render(); // the item appears at once with a "waiting to be sent" mark
        return;
      }
      const outcomes = res.outcomes || [];
      const added = outcomes.filter((o) => o.status === "added");
      const exists = outcomes.find((o) => o.status === "exists");
      const merged = outcomes.find((o) => o.status === "merged");
      const inCart = outcomes.find((o) => o.status === "in_cart");
      if (inCart && outcomes.length === 1) {
        this._toastMsg(`${STRINGS.alreadyInCart}: ${this._labelOf(inCart.name)}`, { action: { label: STRINGS.addAnyway, run: () => this._add(text, fromCatalog, true) } });
      } else if (exists && outcomes.length === 1) {
        this._setTab("todo");
        this._toastMsg(`${STRINGS.alreadyOnList}: ${this._labelOf(exists.name)}`);
        this._flash(exists.item_id);
      } else if (merged && outcomes.length === 1) {
        this._toastMsg(`${STRINGS.qtyIncreased}: ${this._labelOf(merged.name)}`, { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null });
        this._flash(merged.item_id);
      } else if (added.length > 1) {
        this._markNew(added.map((o) => o.item_id));
        this._toastMsg(STRINGS.addedN(added.length), { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null });
      }
      if (this._tab !== "todo" && added.length) this._setTab("todo");
    } catch (err) {
      this._toastMsg(`${STRINGS.error}: ${this._err(err)}`);
    }
  }

  _flash(id) {
    setTimeout(() => {
      const row = this._rows.get(id);
      if (!row) return;
      row.classList.remove("flash");
      void row.offsetWidth;
      row.classList.add("flash");
      row.scrollIntoView({ block: "nearest", behavior: "smooth" });
      setTimeout(() => row.classList.remove("flash"), 1600);
    }, 50);
  }

  _markNew(ids) {
    const now = Date.now();
    for (const id of ids) this._newIds.set(id, now);
    setTimeout(() => { for (const id of ids) this._newIds.delete(id); this._render(); }, 10100);
  }

  _searchProducts(query) {
    const q = normName(query);
    if (q.length < 2 || !this._data) return [];
    const scored = [];
    for (const p of this._data.products || []) {
      const names = [p.name, this._label(p), ...(p.aliases || [])].map(normName);
      if (!names.some((n) => wordPrefix(n, q))) continue;
      const starts = names.some((n) => n.startsWith(q)) ? 0 : 1;
      scored.push([starts, -(p.times_bought || 0), -(p.last_bought_at ? Date.parse(p.last_bought_at) : 0), p]);
    }
    scored.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
    return scored.slice(0, 5).map((s) => s[3]);
  }

  _updateAutocomplete() {
    const value = this._input.value;
    if (/[,;]/.test(value)) { this._closeAutocomplete(); return; }
    this._acItems = this._searchProducts(value);
    this._acIndex = -1;
    this._renderAutocomplete();
  }

  _renderAutocomplete() {
    if (!this._acItems.length) { this._closeAutocomplete(); return; }
    const cats = this._catMap();
    const recentDays = Number(this._settings.recent_badge_days ?? 3);
    // the best match is closest to the field (at the bottom of the list, because suggestions are above the field)
    const ordered = this._acItems.map((p, idx) => ({ p, idx }));
    if (!this.hasAttribute("dock-top")) ordered.reverse();
    const nodes = ordered.map(({ p, idx }) => {
      const days = this._daysAgo(p.last_bought_at);
      const el = h("div", { class: "ac-item" + (idx === this._acIndex ? " sel" : ""), role: "option", "aria-selected": String(idx === this._acIndex) },
        icon((cats.get(p.category_id) || {}).icon || "mdi:tag-outline"),
        h("span", { class: "grow", text: this._label(p) }),
        days !== null && days < recentDays ? h("span", { class: "badge", text: STRINGS.boughtAgo(days) }) : null,
        this._pricesOn() && p.last_price !== null && p.last_price !== undefined ? h("span", { class: "price", text: this._money(p.last_price) }) : null);
      el.dataset.idx = String(idx);
      return el;
    });
    this._ac.replaceChildren(...nodes);
    this._ac.classList.add("open");
  }

  _closeAutocomplete() {
    this._acItems = [];
    this._acIndex = -1;
    this._ac.classList.remove("open");
    this._ac.replaceChildren();
  }

  _pickAutocomplete(idx) {
    const product = this._acItems[idx];
    if (!product) return;
    this._input.value = "";
    this._closeAutocomplete();
    if (this._tab === "stock") { this._openStockByName(product.name); return; }
    this._input.focus();
    this._add(product.name, true);
  }

  _onGlobalKey(ev) {
    if (ev.key === "Escape" && this._sheet) { this._closeSheet(); return; }
    if (ev.key !== "/" || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const path = ev.composedPath ? ev.composedPath() : [];
    if (path.some((el) => el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable))) return;
    if (!this.isConnected || this._sheet) return;
    ev.preventDefault();
    this._input.focus();
  }

  /* ---------------- toast */

  _toastMsg(text, { action = null, ms = 4000, priceFor = null } = {}) {
    clearTimeout(this._toastTimer);
    const nodes = [h("span", { class: "msg", text })];
    if (priceFor) {
      // The numeric keyboard of an iPhone has no Enter key, so the OK button and closing the keyboard also save.
      const input = h("input", { type: "text", inputMode: "decimal", placeholder: STRINGS.pricePlaceholder, "aria-label": STRINGS.priceUnit });
      let saved = false;
      const commit = async () => {
        const raw = input.value.trim().replace(",", ".");
        const value = Number(raw);
        if (saved || raw === "" || isNaN(value) || value < 0) return;
        saved = true;
        this._hideToast();
        try {
          await this._call("koszyk/item/update", { item_id: priceFor, price_unit: value }, { queue: true });
        } catch (err) {
          this._toastMsg(`${STRINGS.error}: ${this._err(err)}`);
        }
      };
      input.addEventListener("focus", () => clearTimeout(this._toastTimer));
      input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); commit(); } });
      input.addEventListener("blur", () => {
        if (input.value.trim()) commit();
        else this._toastTimer = setTimeout(() => this._hideToast(), 3000);
      });
      nodes.push(input, h("button", {
        type: "button", class: "ok", text: STRINGS.priceOk, "aria-label": STRINGS.save,
        onpointerdown: (ev) => ev.preventDefault(), // do not take the focus from the field before the click
        onclick: commit,
      }));
    }
    if (action) nodes.push(h("button", { type: "button", text: action.label, onclick: () => { this._hideToast(); action.run(); } }));
    this._toast.replaceChildren(...nodes);
    this._toast.classList.add("show");
    this._toastTimer = setTimeout(() => this._hideToast(), ms);
  }

  _hideToast() {
    clearTimeout(this._toastTimer);
    this._toast.classList.remove("show");
    this._toast.replaceChildren();
  }

  /* ---------------- bottom sheet */

  _openSheet(title, body, footer, { onBack = null } = {}) {
    this._closeSheet();
    const head = h("div", { class: "sheet-h" },
      onBack ? h("button", { type: "button", "aria-label": STRINGS.back, onclick: onBack }, icon("mdi:arrow-left")) : null,
      h("span", { class: "t", text: title }),
      h("button", { type: "button", "aria-label": STRINGS.close, onclick: () => this._closeSheet() }, icon("mdi:close")));
    const sheet = h("div", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-label": title },
      head, h("div", { class: "sheet-b" }, body), footer ? h("div", { class: "sheet-f" }, footer) : null);
    const scrim = h("div", { class: "scrim" }, sheet);
    // Close only when the touch started on the backdrop. Otherwise the "click" after a long press on a row
    // (the sheet opens under the finger) would close the newly opened sheet at once.
    let downOnScrim = false;
    scrim.addEventListener("pointerdown", (ev) => { downOnScrim = ev.target === scrim; });
    scrim.addEventListener("click", (ev) => { if (ev.target === scrim && downOnScrim) this._closeSheet(); downOnScrim = false; });
    scrim.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") { ev.stopPropagation(); this._closeSheet(); return; }
      if ((ev.key === "Enter" || ev.key === " ") && ev.target.classList && ev.target.classList.contains("menu-item")) {
        ev.preventDefault();
        ev.target.click();
      }
    });
    sheet.tabIndex = -1;
    this._card.append(scrim);
    this._sheet = scrim;
    sheet.focus({ preventScroll: true });
    return sheet;
  }

  _closeSheet() {
    if (this._sheet) { this._sheet.remove(); this._sheet = null; }
  }

  _categorySelect(value, cls) {
    const select = h("select", { class: cls || "inp", "aria-label": STRINGS.category });
    const cats = [...this._catMap().values()].sort((a, b) => (a.order || 0) - (b.order || 0));
    for (const c of cats) if (!c.hidden || c.id === value) select.append(h("option", { value: c.id, text: this._label(c), selected: c.id === value }));
    return select;
  }

  _unitSelect(value, cls) {
    const select = h("select", { class: cls || "inp", "aria-label": STRINGS.unit });
    select.append(h("option", { value: "", text: "—" }));
    for (const u of UNITS) select.append(h("option", { value: u, text: this._unit(u), selected: u === value }));
    return select;
  }

  /* ---------------- import */

  _recent() {
    const list = this._loadJSON(LS_RECENT, []);
    return Array.isArray(list) ? list.filter((r) => r && typeof r.text === "string").slice(0, RECENT_MAX) : [];
  }

  /* Recently pasted lists stay only in this app on this device (they are not sent to the server). */
  _rememberPasted(text) {
    const list = [{ text, at: Date.now() }, ...this._recent().filter((r) => r.text !== text)].slice(0, RECENT_MAX);
    try { localStorage.setItem(LS_RECENT, JSON.stringify(list)); } catch (e) { /* localStorage is full */ }
  }

  /* Shared by "Paste" and "Create my shopping list": a preview online, adding to the queue without a preview offline. */
  async _splitText(text, { go, err, back, products = [] }) {
    go.disabled = true;
    go.classList.add("busy");
    err.textContent = "";
    try {
      if (!this._online()) {
        if (text) await this._call("koszyk/item/add", { text, force: true }, { queue: true });
        for (const p of products) await this._call("koszyk/item/add", { text: p.name, from_catalog: true, force: true }, { queue: true });
        this._closeSheet();
        this._setTab("todo");
        this._render();
        return;
      }
      const preview = await this._call("koszyk/import/preview", { text, product_ids: products.map((p) => p.id), language: LANG });
      if (go.isConnected) this._openPreview(preview, back);
    } catch (e) {
      err.textContent = `${STRINGS.error}: ${this._err(e)}`;
      go.disabled = false;
      go.classList.remove("busy");
      if (!this._online()) go.textContent = STRINGS.addNoPreview;
    }
  }

  _openImport(text) {
    this._closeAutocomplete();
    const ai = (this._data && this._data.ai) || {};
    const online = this._online();
    const area = h("textarea", { rows: "8", placeholder: STRINGS.importPlaceholder, "aria-label": STRINGS.importTitle });
    area.value = text || "";
    const err = h("div", { class: "inline-err", role: "alert" });
    const go = h("button", { class: "btn fill", type: "button", text: online ? STRINGS.split : STRINGS.addNoPreview });
    const footer = [h("span", { class: "grow", text: !online ? STRINGS.offlineNoPreview : ai.paste ? STRINGS.modeAi : STRINGS.modeLocal }), go];
    const recentBox = h("div");
    const recent = this._recent();
    if (recent.length) {
      recentBox.append(
        h("div", { class: "sect" }, h("span", { text: STRINGS.recentTitle }), h("button", { class: "link", type: "button", text: STRINGS.recentClear,
          onclick: () => { localStorage.removeItem(LS_RECENT); recentBox.replaceChildren(); } })),
        ...recent.map((r) => h("div", { class: "rec" },
          h("span", { class: "txt" }, h("span", { text: r.text.split(/\s*\n\s*/).join(", ") }),
            h("span", { class: "sub", text: new Date(r.at).toLocaleString(LOCALE, { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" }) })),
          h("button", { class: "link", type: "button", text: STRINGS.recentUse, onclick: () => { area.value = r.text; area.focus(); } }))));
    }
    this._openSheet(STRINGS.importTitle, [h("label", { class: "field" + (recent.length ? " short" : "") }, area), err, recentBox], footer);
    go.addEventListener("click", () => {
      const value = area.value.trim();
      if (!value) { err.textContent = STRINGS.pasteAtLeastOne; return; }
      this._rememberPasted(value);
      this._splitText(value, { go, err, back: () => this._openImport(value) });
    });
    if (!text) setTimeout(() => area.focus(), 50);
  }

  /* "Create my shopping list": dictating with the keyboard, typing or choosing from the most often bought products. */
  _openCreate(text = "", chosen = new Set()) {
    const area = h("textarea", { rows: "4", placeholder: STRINGS.createPlaceholder, "aria-label": STRINGS.createButton });
    area.value = text;
    const err = h("div", { class: "inline-err", role: "alert" });
    const frequent = ((this._data && this._data.products) || []).filter((p) => p.times_bought > 0)
      .sort((a, b) => b.times_bought - a.times_bought || String(b.last_bought_at || "").localeCompare(String(a.last_bought_at || ""))).slice(0, FREQUENT_MAX);
    const chips = frequent.map((p) => {
      const chip = h("button", { class: "chip", type: "button", text: this._label(p), "aria-pressed": String(chosen.has(p.id)) });
      chip.addEventListener("click", () => {
        if (!chosen.delete(p.id)) chosen.add(p.id);
        chip.setAttribute("aria-pressed", String(chosen.has(p.id)));
      });
      return chip;
    });
    const online = this._online();
    const go = h("button", { class: "btn fill", type: "button", text: online ? STRINGS.createNext : STRINGS.addNoPreview });
    const hint = /Windows/.test(navigator.userAgent) ? STRINGS.createHintWindows : STRINGS.createHint;
    this._openSheet(STRINGS.createButton, [
      h("div", { class: "tip" }, icon("mdi:microphone"), h("span", { text: hint })),
      h("label", { class: "field short" }, area), err,
      chips.length ? h("div", { class: "sect", text: STRINGS.createFrequent }) : null, h("div", { class: "chips" }, chips),
    ], [h("span", { class: "grow", text: online ? "" : STRINGS.offlineNoPreview }), go]);
    go.addEventListener("click", () => {
      const typed = area.value.trim();
      const products = frequent.filter((p) => chosen.has(p.id));
      if (!typed && !products.length) { err.textContent = STRINGS.createEmpty; return; }
      this._splitText(typed, { products, go, err, back: () => this._openCreate(typed, chosen) });
    });
  }

  _openPreview(preview, onBack) {
    const rows = preview.rows || [];
    const cats = this._catMap();
    const state = rows.map((r) => ({ ...r }));
    const addBtn = h("button", { class: "btn fill", type: "button" });
    const updateCount = () => {
      const n = state.filter((r) => r.include).length;
      addBtn.replaceChildren(h("span", { text: STRINGS.addN(n) }));
      addBtn.disabled = n === 0;
    };
    const persons = Object.values((this._hass && this._hass.states) || {})
      .filter((s) => s.entity_id.startsWith("person.")).map((s) => s.attributes.friendly_name || s.entity_id);
    const who = h("select", { class: "inp", "aria-label": STRINGS.fromWhom }, h("option", { value: "", text: STRINGS.nobody }),
      ...persons.map((p) => h("option", { value: p, text: p })));
    const body = [];
    if (preview.error) body.push(h("div", { class: "notice", text: STRINGS.aiFallback }));
    if (persons.length) body.push(h("label", { class: "field" }, h("span", { text: STRINGS.fromWhom }), who));
    const grouped = new Map();
    state.forEach((r) => { if (!grouped.has(r.category_id)) grouped.set(r.category_id, []); grouped.get(r.category_id).push(r); });
    const orderedCats = [...grouped.keys()].sort((a, b) => ((cats.get(a) || {}).order || 999) - ((cats.get(b) || {}).order || 999));
    for (const cid of orderedCats) {
      const list = grouped.get(cid);
      body.push(h("div", { class: "pv-cat", text: `${this._label(cats.get(cid) || { name: cid })} (${list.length})` }));
      for (const r of list) {
        const cb = h("input", { type: "checkbox", checked: r.include, "aria-label": this._label(r) });
        cb.addEventListener("change", () => { r.include = cb.checked; updateCount(); });
        const name = h("input", { class: "inp n", value: this._label(r), "aria-label": STRINGS.name });
        const original = r.name, shown = name.value;
        name.addEventListener("input", () => { r.name = name.value === shown ? original : name.value; });
        const qty = h("input", { class: "inp q", value: r.qty !== null && r.qty !== undefined ? this._num(r.qty) : "", inputMode: "decimal", "aria-label": STRINGS.qty });
        qty.addEventListener("input", () => { const v = Number(qty.value.replace(",", ".")); r.qty = qty.value.trim() && !isNaN(v) && v > 0 ? v : null; });
        const unit = this._unitSelect(r.unit, "inp u");
        unit.addEventListener("change", () => { r.unit = unit.value || null; });
        const cat = this._categorySelect(r.category_id, "inp c");
        cat.addEventListener("change", () => { r.category_id = cat.value; r.category_changed = true; });
        const flags = [];
        if (r.on_list) flags.push(STRINGS.onList);
        else if (r.in_cart) flags.push(STRINGS.inCart);
        else if (r.bought_days_ago !== null && r.bought_days_ago !== undefined && r.bought_days_ago < Number(this._settings.recent_badge_days ?? 3)) flags.push(STRINGS.boughtAgo(r.bought_days_ago));
        if (r.needs_review) flags.push(STRINGS.check);
        body.push(h("div", { class: "pv-row" }, cb, name, qty, unit, cat));
        if (flags.length) body.push(h("div", { class: "pv-flag", text: flags.join(" · ") }));
      }
    }
    updateCount();
    addBtn.addEventListener("click", async () => {
      const chosen = state.filter((r) => r.include && String(r.name).trim()).map((r) => ({
        name: String(r.name).trim(), qty: r.qty, unit: r.qty ? r.unit || "szt" : null, note: r.note || null,
        category_id: r.category_id, category_source: r.category_source, category_changed: !!r.category_changed,
      }));
      if (!chosen.length) return;
      addBtn.disabled = true;
      try {
        const res = await this._call("koszyk/import/commit", { rows: chosen, added_by: who.value || null }, { queue: true });
        this._closeSheet();
        this._setTab("todo");
        const added = (res.outcomes || []).filter((o) => o.status === "added").map((o) => o.item_id);
        this._markNew(added);
        this._toastMsg(STRINGS.addedN(res.queued ? chosen.length : added.length),
          { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null, ms: 6000 });
      } catch (e) {
        addBtn.disabled = false;
        this._toastMsg(`${STRINGS.error}: ${this._err(e)}`);
      }
    });
    this._openSheet(STRINGS.recognized(rows.length), body, [h("span", { class: "grow" }), addBtn], { onBack });
  }

  /* ---------------- editing */

  _openEdit(id) {
    const item = this._data && (this._data.items || []).find((i) => i.id === id);
    if (!item) return;
    const label = this._label(item);
    const name = h("input", { value: label, "aria-label": STRINGS.name });
    const qty = h("input", { value: item.qty !== null && item.qty !== undefined ? this._num(item.qty) : "", inputMode: "decimal" });
    const unit = this._unitSelect(item.unit);
    const note = h("input", { value: item.note || "" });
    const cat = this._categorySelect(item.category_id);
    const price = h("input", { value: item.price_unit !== null && item.price_unit !== undefined ? this._num(item.price_unit) : "", inputMode: "decimal" });
    const body = [
      h("label", { class: "field" }, h("span", { text: STRINGS.name }), name),
      h("div", { class: "two" }, h("label", { class: "field" }, h("span", { text: STRINGS.qty }), qty), h("label", { class: "field" }, h("span", { text: STRINGS.unit }), unit)),
      h("label", { class: "field" }, h("span", { text: STRINGS.note }), note),
      h("label", { class: "field" }, h("span", { text: STRINGS.category }), cat),
      h("label", { class: "field" }, h("span", { text: STRINGS.priceUnit }), price),
    ];
    const save = h("button", { class: "btn fill", type: "button", text: STRINGS.save });
    const del = h("button", { class: "btn", type: "button", text: STRINGS.remove });
    this._openSheet(STRINGS.editTitle, body, [del, h("span", { class: "grow" }), save]);
    save.addEventListener("click", async () => {
      const changes = {};
      const n = name.value.trim();
      if (n && n !== label) changes.name = n;
      const qv = qty.value.trim() ? Number(qty.value.trim().replace(",", ".")) : null;
      if (qv !== (item.qty ?? null) && (qv === null || !isNaN(qv))) changes.qty = qv;
      const uv = unit.value || null;
      if (uv !== (item.unit || null)) changes.unit = uv;
      if (qv !== null && !uv && !item.unit) changes.unit = "szt";
      if ((note.value.trim() || null) !== (item.note || null)) changes.note = note.value.trim() || null;
      if (cat.value !== item.category_id) changes.category_id = cat.value;
      const pv = price.value.trim() ? Number(price.value.trim().replace(",", ".")) : null;
      if (pv !== (item.price_unit ?? null) && (pv === null || !isNaN(pv))) changes.price_unit = pv;
      this._closeSheet();
      if (!Object.keys(changes).length) return;
      try { await this._call("koszyk/item/update", { item_id: id, ...changes }, { queue: true }); }
      catch (e) { this._toastMsg(`${STRINGS.error}: ${this._err(e)}`); }
    });
    del.addEventListener("click", async () => {
      this._closeSheet();
      try {
        const res = await this._call("koszyk/item/delete", { item_id: id }, { queue: true });
        this._toastMsg(`${STRINGS.removedToast}: ${label}`, { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null });
      } catch (e) { this._toastMsg(`${STRINGS.error}: ${this._err(e)}`); }
    });
  }

  /* ---------------- finishing shopping */

  _openFinish() {
    const listId = "koszyk-stores";
    const store = h("input", { list: listId, placeholder: STRINGS.storePlaceholder, "aria-label": STRINGS.store });
    const datalist = h("datalist", { id: listId }, ...((this._data && this._data.stores) || []).map((s) => h("option", { value: s })));
    const save = h("button", { class: "btn fill", type: "button", text: STRINGS.save });
    this._openSheet(STRINGS.finishTitle, [h("label", { class: "field" }, h("span", { text: STRINGS.store }), store), datalist], [h("span", { class: "grow" }), save]);
    save.addEventListener("click", async () => {
      save.disabled = true;
      try {
        const res = await this._call("koszyk/finish", { store: store.value.trim() || null }, { queue: true });
        this._closeSheet();
        this._setTab("todo");
        const skipped = (res.stock_skipped || []).map((n) => this._labelOf(n));
        this._toastMsg(skipped.length ? `${STRINGS.finishedToast}. ${STRINGS.stockSkipped(skipped)}` : STRINGS.finishedToast, { action: res.undo ? { label: STRINGS.undo, run: () => this._undo(res.undo) } : null, ms: 10000 });
      } catch (e) {
        save.disabled = false;
        this._toastMsg(`${STRINGS.error}: ${this._err(e)}`);
      }
    });
  }

  /* ---------------- menu, categories, settings */

  _canAdmin() {
    return !this._settings.settings_admin_only || (this._hass && this._hass.user && this._hass.user.is_admin);
  }

  _openMenu() {
    const item = (iconName, label, run) => h("div", { class: "menu-item", role: "button", tabindex: "0", onclick: run }, icon(iconName), h("span", { text: label }));
    const body = [item("mdi:format-list-bulleted", STRINGS.products, () => { this._prodFilter = { query: "", category: "" }; this._openProducts(); }),
      item("mdi:history", STRINGS.history, () => this._openHistory({ onBack: () => this._openMenu() }))];
    if (this._canAdmin()) {
      body.push(item("mdi:shape-outline", STRINGS.menuCategories, () => this._openCategories()), item("mdi:cog-outline", STRINGS.menuSettings, () => this._openSettings()));
    } else body.push(h("div", { class: "notice", text: STRINGS.adminOnly }));
    const choice = (code) => h("button", { class: "chip", type: "button", text: code.toUpperCase(), "data-lang": code, "aria-pressed": String(LANG === code),
      "aria-label": { pl: "Polski", en: "English" }[code], onclick: () => this._chooseLanguage(code) });
    body.push(h("div", { class: "lang-row" }, icon("mdi:translate"), h("span", { text: STRINGS.language }), choice("pl"), choice("en")));
    body.push(h("div", { class: "notice", text: `Koszyk ${CARD_VERSION}` }));
    this._openSheet(STRINGS.more, body, null);
  }

  _chooseLanguage(code) {
    try { localStorage.setItem(LS_LANG, code); } catch (e) { /* localStorage disabled */ }
    applyLanguage(code);
    this._openMenu();
  }

  _openCategories() {
    const list = [...this._catMap().values()].sort((a, b) => (a.order || 0) - (b.order || 0)).map((c) => ({ ...c, original: c.name, shown: this._label(c), keywords_user: [...(c.keywords_user || [])] }));
    const box = h("div");
    const draw = () => {
      box.replaceChildren(...list.map((c, idx) => {
        const name = h("input", { class: "inp", value: c.name === c.original ? c.shown : c.name, "aria-label": STRINGS.name });
        name.addEventListener("input", () => { c.name = name.value === c.shown ? c.original : name.value; });
        const ic = h("input", { class: "inp", value: c.icon || "", placeholder: "mdi:tag-outline", "aria-label": STRINGS.icon });
        ic.addEventListener("input", () => { c.icon = ic.value.trim(); });
        const kw = h("input", { class: "inp", value: (c.keywords_user || []).join(", "), placeholder: STRINGS.keywords, "aria-label": STRINGS.keywords });
        kw.addEventListener("input", () => { c.keywords_user = kw.value.split(",").map((s) => s.trim()).filter(Boolean); });
        const hidden = h("input", { type: "checkbox", checked: !!c.hidden, disabled: c.id === "inne" });
        hidden.addEventListener("change", () => { c.hidden = hidden.checked; });
        const move = (d) => { const j = idx + d; if (j < 0 || j >= list.length || list[j].id === "inne" || c.id === "inne") return; [list[idx], list[j]] = [list[j], list[idx]]; draw(); };
        return h("div", { class: "cat-edit" },
          h("div", { class: "top" }, icon(c.icon || "mdi:tag-outline"), name,
            h("button", { type: "button", "aria-label": STRINGS.up, onclick: () => move(-1) }, "↑"),
            h("button", { type: "button", "aria-label": STRINGS.down, onclick: () => move(1) }, "↓")),
          h("div", { class: "two" }, ic, h("label", { class: "chkline" }, hidden, h("span", { text: STRINGS.hidden }))),
          kw);
      }));
    };
    draw();
    const add = h("button", { class: "btn", type: "button", text: STRINGS.addCategory, onclick: () => {
      const inneIdx = list.findIndex((c) => c.id === "inne");
      list.splice(inneIdx < 0 ? list.length : inneIdx, 0, { name: STRINGS.newCategory, icon: "mdi:tag-outline", keywords_user: [], hidden: false });
      draw();
    } });
    const save = h("button", { class: "btn fill", type: "button", text: STRINGS.save });
    const recalc = h("button", { class: "btn", type: "button", text: STRINGS.recategorize });
    this._openSheet(STRINGS.categoriesTitle, [box, h("div", { class: "notice", text: STRINGS.recategorizeHint }), recalc], [add, h("span", { class: "grow" }), save], { onBack: () => this._openMenu() });
    const store = () => this._call("koszyk/categories/update", { categories: list.map((c, i) => (
      { id: c.id, name: c.name, icon: c.icon, order: c.id === "inne" ? 999 : (i + 1) * 10, hidden: !!c.hidden, keywords_user: c.keywords_user })) });
    save.addEventListener("click", async () => {
      try { await store(); this._closeSheet(); this._toastMsg(STRINGS.saved); }
      catch (e) { this._toastMsg(`${STRINGS.error}: ${this._err(e)}`); }
    });
    recalc.addEventListener("click", async () => {
      recalc.disabled = true;
      try {
        await store(); // save first, otherwise the recalculation would use the old keywords
        const r = await this._call("koszyk/recategorize", { include_ai: true });
        this._closeSheet();
        this._toastMsg(STRINGS.recategorized(r.changed));
      } catch (e) { recalc.disabled = false; this._toastMsg(`${STRINGS.error}: ${this._err(e)}`); }
    });
  }

  _openSettings() {
    const s = { ...this._settings };
    delete s.product_editors; // sent only when the list of people was loaded
    const L = STRINGS.settingLabels;
    const body = [];
    if (this._hass && this._hass.user && this._hass.user.is_admin) {
      const box = h("div", null, h("div", { class: "notice", text: STRINGS.editorsOffline }));
      body.push(h("div", { class: "sect", text: STRINGS.editorsTitle }), box, h("div", { class: "notice", text: STRINGS.editorsHint }));
      if (this._online()) this._loadEditors(s, box);
    }
    const bool = (key) => {
      const cb = h("input", { type: "checkbox", checked: !!s[key] });
      cb.addEventListener("change", () => { s[key] = cb.checked; });
      body.push(h("label", { class: "chkline" }, cb, h("span", { text: L[key] })));
    };
    const num = (key) => {
      const inp = h("input", { type: "number", value: String(s[key] ?? 0), inputMode: "numeric" });
      inp.addEventListener("input", () => { s[key] = parseInt(inp.value, 10) || 0; });
      body.push(h("label", { class: "field" }, h("span", { text: L[key] }), inp));
    };
    ["sidebar_panel", "ai_enabled", "ai_paste_mode", "show_prices", "ask_price_on_buy", "settings_admin_only"].forEach(bool);
    ["ai_timeout_s", "recent_badge_days", "auto_finish_hours", "receipt_retention_days", "backup_keep"].forEach(num);
    const sort = h("select", null, h("option", { value: "alpha", text: STRINGS.sortAlpha, selected: s.sort_within_category === "alpha" }),
      h("option", { value: "added", text: STRINGS.sortAdded, selected: s.sort_within_category === "added" }));
    sort.addEventListener("change", () => { s.sort_within_category = sort.value; });
    body.push(h("label", { class: "field" }, h("span", { text: L.sort_within_category }), sort));
    const styleSel = h("select", null, ...Object.entries(STRINGS.categoryStyles).map(([value, text]) =>
      h("option", { value, text, selected: (s.category_style || "tinted") === value })));
    styleSel.addEventListener("change", () => { s.category_style = styleSel.value; });
    body.push(h("label", { class: "field" }, h("span", { text: STRINGS.categoryStyleLabel }), styleSel));
    const cur = h("input", { value: s.currency || "PLN" });
    cur.addEventListener("input", () => { s.currency = cur.value.trim() || "PLN"; });
    body.push(h("label", { class: "field" }, h("span", { text: L.currency }), cur));
    body.push(h("div", { class: "notice", text: STRINGS.receiptPrivacy }));
    const save = h("button", { class: "btn fill", type: "button", text: STRINGS.save });
    this._openSheet(STRINGS.settingsTitle, body, [h("span", { class: "grow" }), save], { onBack: () => this._openMenu() });
    save.addEventListener("click", async () => {
      const { ai_task_entity, ai_receipt_entity, ...rest } = s;
      try { await this._call("koszyk/settings/update", { settings: rest }); this._closeSheet(); this._toastMsg(STRINGS.saved); }
      catch (e) { this._toastMsg(`${STRINGS.error}: ${this._err(e)}`); }
    });
  }

  async _loadEditors(settings, box) {
    let users;
    try { ({ users } = await this._call("koszyk/users/list", {})); } catch (e) { return; }
    const chosen = new Set((this._settings.product_editors || []).filter((id) => users.some((u) => u.id === id)));
    const store = () => { settings.product_editors = [...chosen]; };
    store();
    box.replaceChildren(...users.map((u) => {
      const cb = h("input", { type: "checkbox", checked: u.is_admin || chosen.has(u.id), disabled: u.is_admin });
      cb.addEventListener("change", () => { if (cb.checked) chosen.add(u.id); else chosen.delete(u.id); store(); });
      return h("label", { class: "chkline" }, cb, h("span", { text: u.is_admin ? STRINGS.editorsAdmin(u.name) : u.name }));
    }));
  }

  /* ---------------- receipts */

  _syncReceipts() {
    const receipts = (this._data && this._data.receipts) || [];
    const processing = receipts.some((r) => r.status === "processing");
    const review = receipts.find((r) => r.status === "review");
    this._receiptBtn.classList.toggle("busy", processing);
    const dot = this._receiptBtn.querySelector(".dot");
    if (review && !dot) this._receiptBtn.append(h("span", { class: "dot" }));
    if (!review && dot) dot.remove();
    for (const r of receipts) {
      const prev = this._receiptState[r.id];
      if (prev === r.status) continue;
      this._receiptState[r.id] = r.status;
      if (prev === "processing" && r.status === "failed") {
        this._toastMsg(STRINGS.receiptFailed, { action: { label: STRINGS.receiptDiscard, run: () => this._call("koszyk/receipt/discard", { receipt_id: r.id }) } });
      }
      if (prev === "processing" && r.status === "review" && !this._sheet) this._openReceiptReview(r);
    }
  }

  _onReceiptButton() {
    const receipts = (this._data && this._data.receipts) || [];
    const review = receipts.find((r) => r.status === "review");
    if (review) { this._openReceiptReview(review); return; }
    if (receipts.some((r) => r.status === "processing")) { this._toastMsg(STRINGS.receiptProcessing); return; }
    const pick = (capture) => {
      const input = h("input", { type: "file", accept: "image/*,application/pdf", style: "display:none" });
      if (capture) input.setAttribute("capture", "environment");
      input.addEventListener("change", () => { if (input.files && input.files[0]) this._uploadReceipt(input.files[0]); input.remove(); });
      this.shadowRoot.append(input);
      input.click();
      this._closeSheet();
    };
    const item = (iconName, label, run) => h("div", { class: "menu-item", role: "button", tabindex: "0", onclick: run }, icon(iconName), h("span", { text: label }));
    this._openSheet(STRINGS.receipt, [
      item("mdi:camera-outline", STRINGS.receiptTake, () => pick(true)),
      item("mdi:file-image-outline", STRINGS.receiptPick, () => pick(false)),
      h("div", { class: "notice", text: STRINGS.receiptPrivacy }),
    ], null);
  }

  async _uploadReceipt(file) {
    if (file.size > 10 * 1024 * 1024) { this._toastMsg(STRINGS.receiptTooBig); return; }
    const form = new FormData();
    form.append("file", file, "upload");
    this._receiptBtn.classList.add("busy");
    this._toastMsg(STRINGS.receiptProcessing);
    try {
      const resp = await this._hass.fetchWithAuth("/api/koszyk/receipt", { method: "POST", body: form });
      if (!resp.ok) {
        const error = new Error(resp.statusText);
        try {
          const data = await resp.json();
          error.message = data.message || error.message;
          error.translation_key = data.code;
        } catch (e) { /* no JSON */ }
        throw error;
      }
      const data = await resp.json();
      this._receiptState[data.receipt_id] = "processing";
    } catch (e) {
      this._receiptBtn.classList.remove("busy");
      this._toastMsg(`${STRINGS.receiptFailed}: ${this._err(e)}`);
    }
  }

  /* Name field with suggestions from the product list: choose a product or type any name. */
  _nameField(value, matched, onChange) {
    let chosen = matched || null;
    const input = h("input", { class: "inp n", value: matched ? this._label(matched) : value, "aria-label": STRINGS.receiptProduct, autocomplete: "off", maxlength: "100" });
    const box = h("div", { class: "sug" });
    const close = () => { box.classList.remove("open"); box.replaceChildren(); };
    const pick = (name, product) => { input.value = name; chosen = product; close(); onChange(); };
    const product = () => chosen || this._findProduct(normName(input.value));
    const open = () => {
      const typed = input.value.trim();
      const norm = normName(typed);
      const inCart = () => {
        const ids = new Set((this._data.items || []).filter((i) => i.status === "bought").map((i) => i.product_id));
        return this._data.products.filter((p) => ids.has(p.id)).slice(0, 5);
      };
      const found = norm ? this._searchProducts(typed) : inCart();
      const nodes = found.filter((p) => normName(this._label(p)) !== norm).map((p) => h("button", { type: "button", text: this._label(p), onclick: () => pick(this._label(p), p) }));
      if (norm && nodes.length && !this._findProduct(norm)) nodes.push(h("button", { class: "new", type: "button", text: STRINGS.receiptNewNamed(typed), onclick: () => pick(typed, null) }));
      box.replaceChildren(...nodes);
      box.classList.toggle("open", nodes.length > 0);
    };
    box.addEventListener("pointerdown", (ev) => ev.preventDefault()); // do not take the focus from the field before the click
    input.addEventListener("input", () => { chosen = null; onChange(); open(); });
    input.addEventListener("focus", open);
    input.addEventListener("blur", close);
    input.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && box.classList.contains("open")) { ev.stopPropagation(); close(); } });
    return { input, box, product };
  }

  _openReceiptReview(receipt) {
    const products = this._productMap();
    const decisions = [];
    const cards = [];
    const body = [];
    if (receipt.store || receipt.date) body.push(h("div", { class: "notice", text: [receipt.store, receipt.date, receipt.total !== null && receipt.total !== undefined ? this._money(receipt.total) : null].filter(Boolean).join(" · ") }));
    if (receipt.check && receipt.check.warning) body.push(h("div", { class: "inline-err", text: STRINGS.receiptSumWarn(this._money(receipt.check.computed), this._money(receipt.total)) }));
    const deposits = [];
    (receipt.lines || []).forEach((line, index) => {
      if (line.kind === "deposit") { deposits.push(line); return; }
      if (line.kind !== "product") return;
      const decision = { index, product_id: line.product_id || null, skip: false, new_name: null, unit_price: line.unit_price };
      decisions.push(decision);
      const matched = products.get(line.product_id);
      const price = h("input", { class: "inp p", inputMode: "decimal", "aria-label": STRINGS.receiptPrice,
        value: line.unit_price !== null && line.unit_price !== undefined ? this._num(line.unit_price) : "" });
      const status = h("span");
      const card = h("div", { class: "rc-line" });
      const skip = h("button", { class: "link", type: "button" });
      const apply = () => {
        const typed = input.value.trim();
        const product = field.product();
        decision.product_id = product ? product.id : null;
        decision.new_name = (product ? product.name : typed) || null; // a fallback also for a known product, in case someone removed it in the meantime
        const v = parseAmount(price.value);
        decision.unit_price = v === undefined ? null : v;
        status.textContent = decision.skip ? STRINGS.receiptSkipped : product ? STRINGS.receiptKnown : typed ? STRINGS.receiptNew : "";
        skip.textContent = decision.skip ? STRINGS.receiptUnskip : STRINGS.receiptSkip;
        input.disabled = price.disabled = decision.skip;
        card.classList.toggle("skipped", decision.skip);
        card.classList.remove("missing");
      };
      const field = this._nameField(String(line.raw_name).toLowerCase(), matched, apply);
      const { input, box } = field;
      skip.addEventListener("click", () => { decision.skip = !decision.skip; apply(); });
      price.addEventListener("input", apply);
      card.append(h("div", { class: "raw" }, h("span", { text: line.raw_name }), skip), h("div", { class: "f" }, input, price), box,
        h("div", { class: "state" }, status, line.discount ? h("span", { text: `${STRINGS.receiptDiscount} ${this._money(line.discount)}` }) : null));
      apply();
      cards.push(card);
      body.push(card);
    });
    if (deposits.length) {
      body.push(h("div", { class: "pv-cat", text: STRINGS.receiptDeposits }));
      for (const d of deposits) body.push(h("div", { class: "notice", text: `${d.raw_name} · ${this._money(d.line_total || 0)}` }));
    }
    const err = h("div", { class: "inline-err", role: "alert" });
    body.push(err);
    const confirm = h("button", { class: "btn fill", type: "button", text: STRINGS.receiptConfirm });
    const discard = h("button", { class: "btn", type: "button", text: STRINGS.receiptDiscard });
    this._openSheet(STRINGS.receiptReview, body, [discard, h("span", { class: "grow" }), confirm]);
    confirm.addEventListener("click", async () => {
      const missing = cards.filter((card, i) => {
        const bad = !decisions[i].skip && !normName(decisions[i].new_name);
        card.classList.toggle("missing", bad);
        return bad;
      });
      if (missing.length) { err.textContent = STRINGS.receiptNeedName; missing[0].scrollIntoView({ block: "center" }); return; }
      confirm.disabled = true;
      try {
        await this._call("koszyk/receipt/commit", { receipt_id: receipt.id, decisions }, { queue: true });
        this._closeSheet();
        this._toastMsg(STRINGS.saved);
      } catch (e) { confirm.disabled = false; err.textContent = `${STRINGS.error}: ${this._err(e)}`; }
    });
    discard.addEventListener("click", async () => {
      this._closeSheet();
      try { await this._call("koszyk/receipt/discard", { receipt_id: receipt.id }); } catch (e) { /* ignore */ }
    });
  }
}

/* ------------------------------------------------------------------ page in the Home Assistant sidebar */

const PANEL_STYLE = `
:host { display: flex; flex-direction: column; height: 100vh; height: 100dvh; box-sizing: border-box;
  padding: var(--safe-area-inset-top, env(safe-area-inset-top, 0px)) var(--safe-area-content-inset-right, 0px) 0 var(--safe-area-content-inset-left, 0px); background: var(--app-header-background-color, var(--primary-color)); }
header { display: flex; align-items: center; gap: 8px; flex: none; height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box;
  color: var(--app-header-text-color, #fff); border-bottom: var(--app-header-border-bottom, none); font-size: 20px; }
button { display: none; width: 40px; height: 40px; padding: 8px; border: 0; background: none; color: inherit; cursor: pointer; }
:host([menu]) button { display: block; }
koszyk-card { flex: 1; min-height: 0; background: var(--card-background-color, #fff); }
`;

class KoszykPanel extends HTMLElement {
  constructor() {
    super();
    this._menu = h("button", { type: "button", onclick: () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })) },
      icon("mdi:menu"));
    this._title = h("span");
    this._card = document.createElement("koszyk-card");
    this._card.setConfig({});
    this._card.isPanel = true;
    this._card.toggleAttribute("fill", true);
    this.attachShadow({ mode: "open" }).append(h("style", { text: PANEL_STYLE }), h("header", null, this._menu, this._title), this._card);
  }

  set hass(hass) {
    this._hass = hass;
    this._card.hass = hass;
    this._update();
  }

  set narrow(value) {
    this._narrow = value;
    this._update();
  }

  set panel(panel) {
    this._title.textContent = (panel && panel.title) || "Koszyk";
  }

  _update() {
    this.toggleAttribute("menu", !!this._narrow || !!(this._hass && this._hass.dockedSidebar === "always_hidden"));
    this._menu.setAttribute("aria-label", STRINGS.openSidebar);
  }
}

if (!customElements.get("koszyk-card")) {
  customElements.define("koszyk-card", KoszykCard);
  customElements.define("koszyk-panel", KoszykPanel);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "koszyk-card",
    name: "Koszyk",
    description: STRINGS.cardDescription,
    preview: false,
  });
  console.info(`%c KOSZYK %c ${CARD_VERSION} `, "background:#03a9f4;color:#fff;font-weight:700", "");
}
