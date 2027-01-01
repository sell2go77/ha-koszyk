# Koszyk — lista zakupów dla Home Assistant

🇬🇧 [English version](README.md)

Integracja `koszyk` (Python, tylko biblioteka standardowa + API Home Assistanta) oraz karta Lovelace
`custom:koszyk-card` (jeden plik vanilla JS, bez zależności i bez build stepu).

Najważniejsze funkcje:

- szybkie dodawanie z podpowiedziami z katalogu produktów („mleko 2l, chleb; 3x jogurt”),
- automatyczne kategorie (24 kategorie, ponad 400 słów kluczowych, nauka z poprawek),
- wklejanie listy od domowników (podgląd z checkboxami przed dodaniem),
- „Kupione” z cenami, „Zakończ zakupy” z historią cen i statystykami,
- historia zakupów: wizyty z podziałem na miesiące, produkty i kwoty (ostatnie 365 dni),
- zapasy domowe: stan i próg, a braki same trafiają na listę,
- baza produktów z cenami i edycją, z uprawnieniami dla wybranych osób,
- „Cofnij” dla każdej zmiany (10 minut),
- encja `todo.koszyk` (asystent głosowy, automatyzacje) oraz sensor,
- opcjonalnie AI (`ai_task`): kategoryzacja, inteligentne wklejanie, odczyt paragonów.

## Instalacja

1. Zainstaluj pliki jednym z dwóch sposobów:
   - **Marketplace** (Home Assistant 2026.11 lub nowszy, konto administratora, połączenie z GitHubem):
     **Ustawienia → Marketplace**, dodaj repozytorium z linku jako typ *Integracja* i wybierz instalację;
   - **ręcznie:** skopiuj katalog `custom_components/koszyk` do `<config>/custom_components/koszyk`.
2. Zrestartuj Home Assistant po instalacji ręcznej albo gdy HA o to poprosi.
3. **Ustawienia → Urządzenia i usługi → Dodaj integrację → Koszyk.**
   W kreatorze możesz wskazać istniejącą listę (np. `todo.shopping_list`). Otwarte pozycje zostaną
   jednorazowo **skopiowane** do Koszyka. Lista źródłowa nie zostanie zmieniona.

To wszystko: w menu po lewej pojawia się pozycja **Zakupy**, gotowa do użycia. Możesz ją ukryć w Koszyku:
**⋯ → Ustawienia → Pokazuj „Zakupy” w menu bocznym**.

Opcjonalnie możesz dodać kartę także do własnego panelu. Wybierz ją z listy kart (**Koszyk**) albo wklej kod:

```yaml
type: custom:koszyk-card
```

Karta wygląda najlepiej w widoku typu **Panel**. Nie trzeba ręcznie dodawać zasobu JS. Jeśli zaraz po instalacji karty
nie ma na liście, odśwież stronę w przeglądarce.

## Koszyk offline (aplikacja na telefon)

Osobna aplikacja z tą samą kartą, która otwiera się także bez internetu (np. w sklepie bez zasięgu):
pokazuje ostatnio zsynchronizowaną listę, pozwala odhaczać produkty i wysyła zmiany po odzyskaniu połączenia.
Odhaczenie z kolejki ustawia konkretny stan („kupione” / „do kupienia”), więc nie cofnie zakupu, który
w międzyczasie zaznaczył domownik.

Wymaga adresu **HTTPS** (przeglądarki pozwalają na tryb offline tylko na stronach HTTPS), np. Tailscale Serve:

1. Na hoście z Home Assistantem: `sudo tailscale serve --bg 8123`
   (HA będzie dostępny pod `https://<nazwa>.<tailnet>.ts.net`).
2. Zezwól na proxy z tego samego hosta: **Ustawienia → System → Sieć → Serwer HTTP** → włącz
   „X-Forwarded-For” i dodaj zaufane proxy `127.0.0.1` oraz `::1`, zapisz, zrestartuj i **potwierdź** zmianę
   w przeglądarce w ciągu 5 minut (inaczej HA ją wycofa). W HA 2026.12 sekcja `http:` w `configuration.yaml`
   jest ignorowana; w starszych wersjach ustawia się tam `use_x_forwarded_for: true` i `trusted_proxies`.
3. Na telefonie (z włączonym Tailscale) otwórz w **Safari** (iPhone) albo **Chrome** (Android)
   `https://<nazwa>.<tailnet>.ts.net/koszyk_files/app/index.html` i od razu wybierz
   **Udostępnij → Do ekranu początkowego** (Android: **Zainstaluj aplikację**). Nie loguj się w Safari —
   aplikacja z ekranu początkowego ma osobną pamięć.
4. Otwórz aplikację **z ikony** i dopiero tam zaloguj się kontem HA.

Ważne:

- Aplikacja pokazuje listę z chwili **ostatniego otwarcia z połączeniem** (godzina jest na pomarańczowym pasku
  „Offline”). Produkty dopisane później przez domowników zobaczysz dopiero po otwarciu jej z internetem —
  najlepiej otwórz ją przed wyjściem do sklepu.
- Adres jest w sieci Tailscale, więc do synchronizacji Tailscale musi być włączony — także w domowym Wi-Fi.
- Bez sieci działają podgląd listy, odhaczanie i dodawanie produktów. Dodany produkt jest od razu widoczny ze
  znacznikiem „czeka na wysłanie” (w kategorii z katalogu, a gdy produkt jest nowy — w „Inne”); kategorię i
  scalenie z istniejącą pozycją ustala HA po odzyskaniu połączenia. Wklejona lista jest dodawana bez podglądu.
  Nie działają: paragony i ustawienia. Ikony kategorii są zastąpione emoji.
- Aplikacja nie zastępuje aplikacji Home Assistant, która bez połączenia nie działa wcale.

## Konfiguracja karty

| Opcja           | Domyślnie   | Opis                                                          |
|-----------------|-------------|---------------------------------------------------------------|
| `default_tab`   | `todo`      | `todo`, `bought` albo `stock`                                 |
| `show_prices`   | `true`      | ceny na liście i w nagłówku                                   |
| `show_header`   | `true`      | pasek postępu i kwoty                                         |
| `dock_position` | `auto`      | `top` przenosi pole dodawania na górę                         |
| `collapse_done` | `true`      | wiersz „Gotowe: …” z ukończonymi kategoriami                  |
| `density`       | `compact`   | `normal` daje wyższe wiersze                                  |
| `columns`       | `auto`      | liczba kolumn na szerokim ekranie (od 900 px)                 |

Obsługa:

- **dotknięcie** wiersza oznacza produkt jako kupiony; w powiadomieniu pojawia się „Cofnij”,
- **przytrzymanie** (450 ms), prawy przycisk myszy albo ołówek otwiera edycję,
- **wklejenie** tekstu z wieloma liniami do pola dodawania otwiera import,
- klawisz `/` przenosi kursor do pola dodawania,
- na wierszu z fokusem Enter/Spacja odhacza pozycję, a Shift+Enter otwiera edycję; Escape zamyka arkusz.

Ustawienia integracji (AI, ceny, auto-zakończenie, retencja paragonów, backupy) są w menu ⋯ karty
oraz w *Opcjach* integracji.

**Wygląd kategorii** zmienisz w menu ⋯ karty → Ustawienia → „Wygląd kategorii”: Klasyczny (bez kolorów),
A — tonowany nagłówek (domyślny), B — karty sekcji, C — pasek akcentu. Każda kategoria ma stały, stonowany kolor,
który działa w jasnym i ciemnym motywie. Wybór jest wspólny dla wszystkich domowników i telefonów.

## Język

Karta jest po polsku, gdy profil w Home Assistancie jest po polsku, a w pozostałych przypadkach po angielsku. Zmienisz to
w menu **⋯ → Język**. Wybór jest zapisany osobno na każdym urządzeniu. Aplikacja offline zaczyna w języku telefonu.

Popularne produkty i domyślne kategorie tłumaczy wbudowany słownik, bez AI i internetu. Marki i nieznane nazwy zostają bez zmian.
Tłumaczenie dotyczy tylko ekranu: w danych zostają nazwy oryginalne, a wpisane „milk” trafia do istniejącego „mleko”.

## Usługi

`koszyk.add_item`, `koszyk.import_text`, `koszyk.mark_bought`, `koszyk.finish_shopping`,
`koszyk.recategorize`, `koszyk.reload`, `koszyk.import_receipt`. Opisy pól są w Narzędziach deweloperskich → Akcje.

Zdarzenie `koszyk_changed` (z polem `action`) pojawia się po każdej zmianie i można go używać w automatyzacjach.

## Encje

- `todo.koszyk` — lista zgodna ze standardem HA. Dodawanie, odhaczanie, edycja i usuwanie trafiają do Koszyka.
- `sensor.koszyk_do_kupienia` — liczba pozycji, w atrybutach nazwy i podział na kategorie.

## Plik danych `koszyk.json`

Wszystkie dane są w `<config>/koszyk/koszyk.json` (UTF-8, wcięcie 2). Kopie zapasowe są w
`<config>/koszyk/backup/` (jedna dziennie, domyślnie trzymanych jest 14).

Najważniejsze sekcje:

| Klucz             | Zawartość                                                                  |
|-------------------|----------------------------------------------------------------------------|
| `schema_version`  | wersja schematu (obecnie `1`)                                              |
| `settings`        | ustawienia                                                                 |
| `categories`      | kategorie: `id`, `name`, `icon`, `order`, `hidden`, `keywords_user`        |
| `items`           | pozycje listy: `status` = `todo` lub `bought`                              |
| `products`        | katalog: nazwy, aliasy, kategoria, historia cen, statystyki                |
| `trips`           | zakończone zakupy (data, sklep, pozycje, suma)                             |
| `receipts`        | paragony (metadane; zdjęcia są w `media/koszyk/paragony`)                  |
| `stores`          | znane sklepy                                                               |

### Bezpieczna ręczna edycja

1. Najlepiej zatrzymaj HA albo wyłącz integrację. Jeśli tego nie zrobisz, integracja wykryje zmianę pliku
   (po czasie modyfikacji), wczyta go ponownie i nałoży na niego oczekujące zmiany.
2. Nie zmieniaj `schema_version`.
3. Nieznane lub błędne wartości są naprawiane przy wczytaniu:
   - nieistniejąca kategoria zmienia się na `inne`,
   - brakujące kategorie wbudowane są dodawane,
   - niepoprawne ustawienia wracają do wartości domyślnych.
4. Jeśli plik nie jest poprawnym JSON-em:
   - uszkodzony plik zostaje zachowany jako `koszyk.json.corrupt-<data>`,
   - wczytywany jest najnowszy poprawny backup,
   - pojawia się powiadomienie w HA.
5. Po edycji możesz wywołać `koszyk.reload`.

## Licencja

[MIT](LICENSE)
