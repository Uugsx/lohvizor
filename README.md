<h1 align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg"><img alt="Lot(h)vizor" src="docs/logo.svg" width="440"></picture></h1>

<p align="center">
  <b>Classifieds prices from around the world in one window.</b><br>
  See where an item is cheaper, get new listings in Telegram and work out resale with your own shipping.
</p>

<p align="center">
  <a href="https://github.com/Uugsx/lohvizor/releases/latest"><img alt="Download" src="https://img.shields.io/github/v/release/Uugsx/lohvizor?label=download&color=ffd00a"></a>
  <a href="https://github.com/Uugsx/lohvizor/actions/workflows/ci.yml"><img alt="Checks" src="https://github.com/Uugsx/lohvizor/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Windows, macOS, Linux" src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-555">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-0d0d0d"></a>
</p>

<p align="center"><a href="README.ru.md">Русский</a></p>

<p align="center"><img alt="Main screen" src="docs/img/hero-en.webp" width="840"></p>

**55 sites in 41 countries:** OLX, Avito, Kleinanzeigen, Craigslist, Kijiji, Leboncoin, Marktplaats,
Blocket, FINN, Vinted, Yahoo! フリマ, Chợ Tốt, Mudah, Haraj and more. Full list:
[docs/SOURCES.md](docs/SOURCES.md).

Everyone runs their own copy: your own bot, your own filters, your data on your own computer.
There is no shared server and no sign-up.
The author only gets what you send with the “Report a problem” button.

## What it looks like

<p align="center"><img alt="Usual price and prices by site" src="docs/img/price-en.webp" width="840"></p>
<p align="center"><img alt="Listings found" src="docs/img/lots-en.webp" width="840"></p>
<p align="center"><img alt="Resale between countries" src="docs/img/resell-en.webp" width="840"></p>
<p align="center"><sub>The pictures show examples, not real listings.</sub></p>

## Features

**Buy for less**

- **Usual price.** One query shows what the item sells for on every site and in every country.
- **Hints.** “15% below the usual price”, a scam warning, “looks like a copy”, the same photo used by another seller.
- **No clutter.** “PlayStation 5” finds consoles, not games, cases and stands for them.
- **Filters.** Price, condition, private seller or shop, site, photos. They work in the query too: “iphone 13 used under 500 usd tashkent”.
- **Any currency.** Live in one country and see prices in dollars, euros or anything else.
- **Shops.** Ozon, Wildberries, DNS, M.Video and eBay next to the classifieds.

**Resell**

- **At home.** What sells well below the market and how much is left after costs.
- **Abroad.** Countries compared with shipping, duty and your own routes ([docs/ROUTES.md](docs/ROUTES.md)).
- **A whole category.** Scan a section of a site: the app finds the models and works out the profit.
- **Swap.** Who is open to a swap, for what, and who adds how much cash. Not sure what you want? See everyone who needs your item.
- **Demand.** Which models sell fast, in how many days, for how much, and where there is profit right now.
- **My stock.** What you bought, spent and earned, with a forecast of the price and the time to sell.
- **Listing text.** A title, a price and a description for the item you are selling.

**Let the bot watch**

- **Telegram bot.** New listings and price drops that match your filters.
- **Hunt.** The bot reports only what can be resold with the profit you want.
- **Morning digest.** Good deals of the day, price drops and stock that has been sitting too long.
- **Price by link.** A shop item is checked every 6 hours.

**And also**

- One-click updates, a backup of all your data in one file, export to Excel.
- English and Russian, light and dark theme.
- A mammoth that lives on the search bar: it eats, sleeps, dances and needs cleaning up after.

Some sites do not let programs in. The search then tries fallback routes and, if none works, says so.
The app does not solve captchas. Details: [docs/BYPASS.md](docs/BYPASS.md).

## Install

Download the file for your system from
**[Releases](https://github.com/Uugsx/lohvizor/releases/latest)**. No Python or terminal needed.

- Windows: `Lohvizor-Setup.exe`
- macOS: `Lohvizor-Apple-Silicon.dmg` or `Lohvizor-Intel.dmg`, drag Lot(h)vizor to Applications
- Linux: `Lohvizor-x86_64.AppImage`, run `chmod +x` on it first
- Android 7 or newer, 64-bit ARM: `Lohvizor-Android.apk`, download it on the phone and open it

The app is not signed, so the system warns on first start. Windows: More info → Run anyway.
macOS: System Settings → Privacy & Security → Open Anyway.
Android: allow installing from your browser or file manager. The app is not from Google Play, so Play Protect
may offer to scan it: you can scan it or choose to install without scanning.

From source: install Python 3.11 or newer, press **Code → Download ZIP**, unpack and run `start.bat`,
`start.command` or `./start.sh`.

The page http://127.0.0.1:8765 opens in your browser. Language and country are at
the top right.

## Telegram bot

1. Press “Connect Telegram” below the search results.
2. In [@BotFather](https://t.me/BotFather) send `/newbot` and copy the token to the page.
3. Open the link and press Start.

Then press “Watch” under a search, or send the bot `/new iphone 13 128`. Set price, city and condition
with `/list`. Never share the token: whoever has it controls your bot. Revoke it with `/revoke`
in @BotFather.

To keep the bot running, tick “Start Lot(h)vizor with the computer” on the Saved tab. The bot is
silent while the computer is off or asleep.

On an Android phone no bot is needed: press “Watch” and allow notifications. The app checks about every
15 minutes, even when it is closed. The phone may delay checks to save battery.

## Your own server

For round-the-clock work on Ubuntu 24.04 or Debian 12 (1 GB of memory is enough):

```bash
sudo apt update && sudo apt install -y git
```
```bash
git clone https://github.com/Uugsx/lohvizor && cd lohvizor && LANG=en_US.UTF-8 ./server.sh
```

The script asks for the bot token and installs a service that survives reboots. Turn the bot off on
your computer first: one bot runs in one place only. Some sites refuse data-center addresses, so
test the search before paying for a long term.

The page has no password, so do not expose it to the internet. View it through SSH and open
http://127.0.0.1:8766:

```bash
ssh -N -L 8766:127.0.0.1:8765 user@server-address
```

Update: `git pull && ./server.sh`. Log: `journalctl -u lohvizor -f`.

## Update and remove

The app tells you about a new version in its window and in Telegram. The “Update” button downloads and installs it; if that fails, use the link to the file and install over the old version. Once a day the app asks GitHub for the latest release number only. Settings, token and database live separately and are
kept in `%LOCALAPPDATA%\Lohvizor` (Windows), `~/Library/Application Support/Lohvizor` (macOS) or
`~/.local/share/lohvizor` (Linux). Remove: untick autostart, press “More → Turn off”, uninstall the app and
delete that folder if you no longer need the data.

## Responsibility

Free software, provided as is (MIT, see `LICENSE`). The author's only server receives problem
reports (`feedback_server/`): the app contacts it only when you press “Send”, after showing you everything that
will be sent. The author cannot see your data
and takes no part in deals. Following each site's rules, checking sellers, taxes and duties are up to
you. Prices and profit are estimates from asking prices, not a promise.

## For developers

Running from source, commands, config and internals: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)
(in Russian). How to propose a change: [CONTRIBUTING.md](CONTRIBUTING.md).
