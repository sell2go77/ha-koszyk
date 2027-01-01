# Koszyk: a shopping list for Home Assistant

🇵🇱 [Polska wersja](README.pl.md)

Koszyk ("basket" in Polish) is a custom integration with its own Lovelace card and an offline phone app.
It uses only the Python standard library and the Home Assistant API. The card is one plain JavaScript file.
The interface is available in **English and Polish**.

- Quick add with suggestions: `2 l milk, bread; 3x yogurt`
- 24 categories in shop order, picked automatically; the list learns from your corrections
- Paste a list from a message and check it before adding
- Prices, price history and "Finish shopping"
- Shopping history: past trips by month, with products and amounts (last 365 days)
- Home stock: set a minimum, and missing products go to the list by themselves
- Product list with editing rights for selected people
- Undo for every change (10 minutes)
- `todo.koszyk` entity for voice assistants and automations
- Optional AI (`ai_task`): categories, smart paste, reading receipts

| To buy | Bought | Stock |
|---|---|---|
| ![Shopping list](docs/list.png) | ![Bought items](docs/bought.png) | ![Home stock](docs/stock.png) |

## Installation

Needs Home Assistant 2026.12 or newer.

<!-- ha-marketplace:exclude-start -->
**Marketplace:** go to **Settings → Marketplace**, choose **Add from link**, paste the address of this repository and select
the type *Integration*. You need an administrator account and a GitHub connection in the Marketplace.

**Manually:** copy `custom_components/koszyk` to `<config>/custom_components/koszyk` and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

After installing, go to **Settings → Devices & services → Add integration → Koszyk**. You can copy open items from an existing
to-do list; the original list is not changed.

That is all: **Shopping** appears in the sidebar and is ready to use. To hide it, open **⋯ → Settings** in Koszyk and turn off
*Show "Shopping" in the sidebar*.

Optional: you can also put the card on your own dashboard. Add a card, choose **Koszyk**, or use this code:

```yaml
type: custom:koszyk-card
```

The card looks best in a view of the type **Panel**. You do not need to add a resource. If the card is not on the list right
after installing, reload the page in the browser.

## Language

The card uses Polish when your Home Assistant profile is in Polish, and English otherwise. To change it, open
**⋯ → Language**. The choice is saved separately on each device. The offline app starts in the language of the phone.

- Common products and the default categories are translated by a built-in dictionary, without AI or internet.
  Brands and names the dictionary does not know stay as you typed them.
- Translation affects only what you see. The data keeps the original names, so one person can use Polish and another
  English on the same list: "milk" adds the existing "mleko".
- Two Polish products can have the same English name, for example "jaja" and "jajka" are both "eggs".
- Units: `pcs` and `pack` are stored as `szt` and `opak`. Use these codes in actions and automations.
  Metric units only (kg, g, dag, l, ml).

## Using the card

- **Tap** a row to mark it as bought.
- **Press and hold**, right-click or use the pencil to edit.
- **Paste** text with several lines into the add field to import a list.
- `/` moves the cursor to the add field. Enter or Space checks off the focused row, Shift+Enter edits it.

| Option          | Default   | Description                                     |
|-----------------|-----------|-------------------------------------------------|
| `default_tab`   | `todo`    | `todo`, `bought` or `stock`                     |
| `show_prices`   | `true`    | prices on the list and in the header            |
| `show_header`   | `true`    | progress bar and totals                         |
| `dock_position` | `auto`    | `top` moves the add field to the top            |
| `collapse_done` | `true`    | "Done: …" row with completed categories         |
| `density`       | `compact` | `normal` makes rows taller                      |
| `columns`       | `auto`    | number of columns on a wide screen (from 900 px) |

AI, prices, category style, receipts and backups are set in **⋯ → Settings**.

## Offline app

The same card as a separate app that also opens without internet. It shows the last synchronised list, lets you check
off and add products, and sends the changes after reconnecting. It needs an **HTTPS** address of your Home Assistant.

1. On the phone open `https://<your address>/koszyk_files/app/index.html` in Safari (iPhone) or Chrome (Android).
2. Choose **Add to Home Screen** or **Install app**.
3. Open the app from its icon and log in there. On iPhone it does not share the login with Safari.

Without a connection you see the list from the last time the app was open online. List preview, receipts and settings
need a connection.

## Actions, event and entities

- Actions: `koszyk.add_item`, `koszyk.import_text`, `koszyk.mark_bought`, `koszyk.finish_shopping`,
  `koszyk.recategorize`, `koszyk.reload`, `koszyk.import_receipt`. The fields are described in
  Developer tools → Actions.
- The `koszyk_changed` event is fired after every change.
- `todo.koszyk` is a standard to-do list. A sensor shows the number of items to buy.

## Data and privacy

- Everything is stored in `<config>/koszyk/koszyk.json`, with daily copies in `<config>/koszyk/backup/` (14 by default).
- Before editing the file by hand, stop Home Assistant or call `koszyk.reload` afterwards. Do not change `schema_version`.
- If Home Assistant has an AI Task entity, Koszyk uses it by default. With a cloud provider, product names, pasted lists and
  receipt photos are sent to that provider. Turn it off with **⋯ → Settings → Enable AI**. Without AI, nothing is sent out.

## Development

```
python -m pytest -q tests
python tests/ui_local.py english
```

The unit tests need `pytest`, `voluptuous` and `aiohttp`. The screen test runs the real card and server code on sample data, without Home Assistant.
Views: `phone360`, `phone412`, `desktop`, `roles`, `english`, `history`. It needs `playwright`, `voluptuous` and Microsoft Edge.
`tests/install_check.py` checks a fresh installation in a Home Assistant container; GitHub Actions runs it on every push.

## License

[MIT](LICENSE)
