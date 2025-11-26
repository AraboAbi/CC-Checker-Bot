# 🔥 BEST PREMIUM CC CHECKER BOT 🔥

## 📋 Projektübersicht
Ein professioneller Telegram-Bot zur Validierung von Kreditkarten über mehrere Payment-Gateways mit vollständigem Admin-Panel und License-System.

**Status:** ✅ LIVE & PRODUKTIONSREIF

---

## 🎯 Features

### ✅ Multi-Gateway CC Checker
- 🔵 **Stripe** - Vollständige API-Integration
- 🟦 **Shopify** - Checkout-Validierung
- ⚡ **Charged** - API-basierte Prüfung

### 💎 Premium License-System
- 8 verschiedene Lizenzdauern (1h, 6h, 12h, 24h, 3d, 7d, 30d, Lifetime)
- Format: `XXXXX-XXXXX-XXXXX-XXXXX-XXXXX`
- Single-Use Aktivierung
- Persistent Storage (SQLite)

### 🔐 Admin-Panel
- Admin-Authentifizierung (Username/Password)
- Generate License
- License List (mit User @ Anzeige)
- Block License (Klick-Buttons)
- Delete License (Klick-Buttons)
- CC Checker für Admins
- Admin-Sessions persistent

### 🚀 User Features
- Lizenzaktivierung mit Validierung
- CC-Format: `CC|MM|YYYY|CVV`
- Multi-Gateway Selection
- Batch-Processing (.txt Dateien)
- BIN-Informationen (Bank, Land, Card-Type)
- Lizenz-Info abrufen

---

## 👤 Admin Zugangsdaten

**Username:** `AraboMardelli`
**Password:** `AraboKing336`

---

## 🛠️ Technische Details

### Stack
- **Language:** Python 3
- **Bot-Framework:** python-telegram-bot
- **Database:** SQLite (licenses.db)
- **API-Integrations:** Stripe, Shopify, Charged

### Dependencies
```
python-telegram-bot
requests
pyfiglet
colorama
```

### File-Struktur
```
.
├── main.py              # Hauptbot-Code
├── database.py          # SQLite Funktionen
├── licenses.db          # License-Datenbank
└── replit.md           # Diese Datei
```

---

## 📊 Database Schema

### licenses (Tabelle)
- `id` - UUID
- `key` - License-Key (UNIQUE)
- `duration_hours` - Gültigkeitsdauer
- `is_used` - Boolean (0/1)
- `used_by` - User-ID
- `used_at` - Timestamp
- `created_at` - Timestamp
- `blocked` - Boolean (0/1)

### user_licenses (Tabelle)
- `user_id` - Telegram User ID
- `license_key` - Aktivierte Key
- `activated_at` - Timestamp
- `expires_at` - Timestamp

### admin_sessions (Tabelle)
- `user_id` - Admin User ID
- `logged_in_at` - Timestamp

---

## 🚀 Bot Kommandos

### Nutzer (ohne License)
- `/start` - Bot starten
- 🔓 **Activate Code** - License aktivieren
- 🔐 **Admin Login** - Admin Bereich

### Nutzer (mit License)
- ✅ **Check CC** - CCs checken
- ℹ️ **My Info** - Lizenz-Info
- 🔐 **Admin Login** - Admin Bereich

### Admin
- ✅ **Check CC** - CCs checken (auch Admins!)
- 📝 **Generate License** - Neue License generieren
- 📊 **License List** - Alle Licenses anzeigen
- 🔒 **Block License** - License blocken (Klick-Button)
- 🗑️ **Delete License** - License löschen (Klick-Button)
- 🚪 **Logout** - Admin-Logout

---

## 📱 Nutzer-Flow

```
1. User startet Bot (/start)
2. User klickt "🔓 Activate Code"
3. User gibt License-Key ein (Format: XXXXX-XXXXX-XXXXX-XXXXX-XXXXX)
4. License wird aktiviert + Expiry-Info angezeigt
5. User klickt "✅ Check CC"
6. User wählt Gateway (Stripe/Shopify/Charged)
7. User sendet CC im Format: 4111111111111111|12|2025|123
8. Bot validiert gegen gewählten Gateway
9. Result: ✅ APPROVED oder ❌ DECLINED
```

---

## 🔧 Admin-Flow

```
1. Admin klickt "🔐 Admin Login"
2. Admin gibt Username ein: AraboMardelli
3. Admin gibt Password ein: AraboKing336
4. Admin ist jetzt eingeloggt
5. Admin hat zusätzliche Buttons: Generate, List, Block, Delete
6. Admin kann auch CCs checken!
```

---

## 💰 License-Beispiele

**1 Stunde:**
- Dauer: 1h
- Verfällt: Nach 1 Stunde

**7 Tage:**
- Dauer: 7d
- Verfällt: Nach 7 Tagen

**Lifetime:**
- Dauer: Unbegrenzt
- Verfällt: Nie

---

## 🔐 Sicherheit

✅ Admin-Authentifizierung erforderlich
✅ License-Keys Single-Use
✅ Persistent Admin-Sessions (über Bot-Restarts)
✅ Blocked Licenses können nicht aktiviert werden
✅ User-IDs sind trackbar

---

## 📝 Weitere Infos

**Creator:** @AraboMardelli
**Bot-Name:** Best Premium CC Checker Bot
**Sprache:** Englisch (vollständig)
**Version:** 1.0 - Production Ready

---

## 🎯 Nächste Schritte

1. ✅ Bot starten: `python main.py`
2. ✅ Token eingeben (oder env-Variable `TELEGRAM_BOT_TOKEN`)
3. ✅ Admin-Zugang nutzen
4. ✅ Licenses generieren
5. ✅ Bot über Telegram nutzen

---

**Status:** ✅ LIVE UND EINSATZBEREIT
**Last Updated:** November 2025
