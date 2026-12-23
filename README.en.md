<h1 align="center">Lot(h)vizor</h1>

<p align="center">
  <b>Classifieds prices from around the world in one window.</b><br>
  See where an item is cheaper, get new listings in Telegram and work out resale with your own shipping.
</p>

<p align="center">
  <a href="https://github.com/Uugsx/lohvizor/releases/latest"><img alt="Download" src="https://img.shields.io/github/v/release/Uugsx/lohvizor?label=download&color=ff9f4a"></a>
  <a href="https://github.com/Uugsx/lohvizor/actions/workflows/ci.yml"><img alt="Checks" src="https://github.com/Uugsx/lohvizor/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Windows, macOS, Linux" src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-555">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-3ecf8e"></a>
</p>

<p align="center"><a href="README.md">Русский</a></p>

---

**52 sites in 41 countries:** OLX, Avito, Kleinanzeigen, Craigslist, Kijiji, Leboncoin, Marktplaats,
Blocket, FINN, Vinted, Yahoo! フリマ, Chợ Tốt, Mudah, Haraj and more. Full list:
[docs/SOURCES.md](docs/SOURCES.md).

Everyone runs their own copy: your own bot, your own filters, your data on your own computer.
There is no shared server and no sign-up.

## Features

- **Usual price.** One query shows what the item usually sells for on every site and in every country.
- **Price spread.** Bars show where most listings sit and what stands out on the cheap side.
- **Filters on results.** Price range, new or used, private seller or shop, site, photos only, sort order.
- **Hints.** A “15% below the usual price” mark and a warning when a price looks too good.
- **Telegram alerts.** The bot reports new listings and price drops, using the filters from the page.
- **Resale.** Compares countries with your own shipping routes, duty and costs ([docs/ROUTES.md](docs/ROUTES.md)).
- **Saved.** Listings you put aside, with photo and price change, plus “bought” and “sold” tracking.
- **Export.** Download the filtered listings as a table for Excel or Numbers.
- **Filters in the query.** “iphone 13 used under 500 usd tashkent” on the page and the same after `/new` in the bot set the price, condition and city right away.
- **Small things.** Recent searches, a link to a search, rates for every currency, Russian and English.

## Install

Download the file for your system from
**[Releases](https://github.com/Uugsx/lohvizor/releases/latest)**. No Python or terminal needed.

- Windows: `Lohvizor-Setup.exe`
- macOS: `Lohvizor-Apple-Silicon.dmg` or `Lohvizor-Intel.dmg`, drag Lot(h)vizor to Applications
- Linux: `Lohvizor-x86_64.AppImage`, run `chmod +x` on it first

The app is not signed, so the system warns on first start. Windows: More info → Run anyway.
macOS: System Settings → Privacy & Security → Open Anyway.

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

Update: install the new version over the old one. Settings, token and database live separately and are
kept in `%LOCALAPPDATA%\Lohvizor` (Windows), `~/Library/Application Support/Lohvizor` (macOS) or
`~/.local/share/lohvizor` (Linux). Remove: untick autostart, press “Turn off”, uninstall the app and
delete that folder if you no longer need the data.

## Responsibility

Free software, provided as is (MIT, see `LICENSE`). The author runs no servers, cannot see your data
and takes no part in deals. Following each site's rules, checking sellers, taxes and duties are up to
you. Prices and profit are estimates from asking prices, not a promise.

## For developers

Running from source, commands, config and internals: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)
(in Russian). How to propose a change: [CONTRIBUTING.md](CONTRIBUTING.md).
