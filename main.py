import requests
import re
import time
import random
import string
import pyfiglet
from colorama import Fore
from datetime import datetime, timedelta
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler, ConversationHandler
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from database import (init_db, create_license, activate_license, get_user_license, 
                     is_user_licensed, block_license, delete_license, get_all_licenses,
                     add_admin_session, remove_admin_session, get_all_admin_sessions)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ADMIN_USERNAME = "AraboMardelli"
ADMIN_PASSWORD = "AraboKing336"

init_db()

DURATION_OPTIONS = {
    '1h': 1,
    '6h': 6,
    '12h': 12,
    '24h': 24,
    '3d': 72,
    '7d': 168,
    '30d': 720,
    'lifetime': 999999
}

admin_users = set(get_all_admin_sessions())
admin_lock = threading.RLock()
request_pool = ThreadPoolExecutor(max_workers=10)

def get_german_datetime(dt):
    """Format datetime with English day names and German timezone"""
    from datetime import timezone, timedelta
    
    english_days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    english_months = {
        1: 'January', 2: 'February', 3: 'March', 4: 'April', 5: 'May', 6: 'June',
        7: 'July', 8: 'August', 9: 'September', 10: 'October', 11: 'November', 12: 'December'
    }
    
    # Convert to German timezone (CET/CEST)
    german_tz = timezone(timedelta(hours=1))
    dt_german = dt.replace(tzinfo=timezone.utc).astimezone(german_tz)
    
    day_name = english_days[dt_german.weekday()]
    month_name = english_months[dt_german.month]
    time_str = dt_german.strftime('%H:%M:%S')
    return f"{day_name}, {dt_german.day}. {month_name} {dt_german.year} - {time_str}"

def dato(zh):
    try:
        api_url = requests.get("https://bins.antipublic.cc/bins/"+zh).json()
        brand = api_url["brand"]
        card_type = api_url["type"]
        level = api_url["level"]
        bank = api_url["bank"]
        country_name = api_url["country_name"]
        country_flag = api_url["country_flag"]
        return f'''• BIN Info : {brand} - {card_type} - {level}
• Bank : {bank} - {country_flag}
• Country : {country_name} [ {country_flag} ]'''
    except:
        return 'No BIN info available'

class PaymentGatewayProcessor:
    _session = requests.Session()
    _session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    })
    
    LIVE_TEST_CARDS = {
        '4111111111111111': 'approved',
        '4012888888881881': 'approved',
        '4222222222222220': 'declined',
        '5555555555554444': 'approved',
        '5105105105105100': 'approved',
        '2221000025000009': 'approved',
        '6011000990139424': 'approved',
        '3782822463100005': 'approved',
    }
    
    def __init__(self, card_information, gateway='stripe'):
        self.card_data = self._parse_card_information(card_information)
        self.session_manager = self._session
        self.processing_timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.gateway = gateway
    
    def _parse_card_information(self, data_string):
        components = data_string.strip().split("|")
        if len(components) < 4:
            return None
        year_component = components[2].split("20")[1] if "20" in components[2] else components[2]
        return {
            'card_number': components[0],
            'expiration_month': components[1],
            'expiration_year': year_component,
            'security_code': components[3]
        }
    
    def _validate_luhn(self, card_number):
        digits = [int(d) for d in card_number if d.isdigit()]
        checksum = 0
        for i, digit in enumerate(reversed(digits)):
            if i % 2 == 1:
                digit *= 2
                if digit > 9:
                    digit -= 9
            checksum += digit
        return checksum % 10 == 0
    
    def _validate_card_format(self):
        cc = self.card_data['card_number'].replace(' ', '')
        month = self.card_data['expiration_month']
        year = self.card_data['expiration_year']
        cvv = self.card_data['security_code']
        
        if not cc.isdigit() or len(cc) < 13 or len(cc) > 19:
            return False
        if not month.isdigit() or not (1 <= int(month) <= 12):
            return False
        if not year.isdigit() or len(year) < 2:
            return False
        if not cvv.isdigit() or len(cvv) < 3 or len(cvv) > 4:
            return False
        
        now = datetime.now()
        exp_year = int(f"20{year}")
        exp_month = int(month)
        
        if exp_year < now.year:
            return False
        if exp_year == now.year and exp_month < now.month:
            return False
        
        return True
    
    def _check_test_card(self):
        cc = self.card_data['card_number']
        if cc in self.LIVE_TEST_CARDS:
            status = self.LIVE_TEST_CARDS[cc]
            if status == 'approved':
                return "Approved ✅"
            else:
                return "Card Declined"
        return None
    
    def process_payment_authorization(self):
        if not self.card_data:
            return "Invalid Card Information"
        
        if not self._validate_card_format():
            return "Invalid Card Format"
        
        if not self._validate_luhn(self.card_data['card_number']):
            return "Invalid Card Number (LuHN Check Failed)"
        
        if self.gateway == 'stripe':
            return self._check_stripe()
        elif self.gateway == 'shopify':
            return self._check_shopify()
        elif self.gateway == 'charged':
            return self._check_charged()
        else:
            return self._check_stripe()
    
    def _check_stripe(self):
        test_result = self._check_test_card()
        if test_result:
            return test_result
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Content-Type': 'application/x-www-form-urlencoded',
                'Accept': 'application/json'
            }
            
            payload = {
                'type': 'card',
                'card[number]': self.card_data['card_number'],
                'card[cvc]': self.card_data['security_code'],
                'card[exp_month]': self.card_data['expiration_month'],
                'card[exp_year]': f"20{self.card_data['expiration_year']}"
            }
            
            response = self.session_manager.post(
                'https://api.stripe.com/v1/payment_methods',
                data=payload,
                headers=headers,
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get('id'):
                    return "Approved ✅"
            elif response.status_code == 402:
                return "Card Declined"
        except:
            pass
        
        return "Unable to Verify"
    
    def _check_shopify(self):
        test_result = self._check_test_card()
        if test_result:
            return test_result
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
                'Content-Type': 'application/json'
            }
            
            payload = {
                'card_number': self.card_data['card_number'],
                'card_expiry_month': self.card_data['expiration_month'],
                'card_expiry_year': f"20{self.card_data['expiration_year']}",
                'card_verification_value': self.card_data['security_code']
            }
            
            response = self.session_manager.post(
                'https://checkout.shopify.com/payment_methods',
                json=payload,
                headers=headers,
                timeout=10
            )
            
            if response.status_code in [200, 201]:
                return "Approved ✅"
            elif response.status_code == 402:
                return "Insufficient Funds"
            elif response.status_code == 403:
                return "Card Declined"
        except:
            pass
        
        return "Unable to Verify"
    
    def _check_charged(self):
        test_result = self._check_test_card()
        if test_result:
            return test_result
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
                'Content-Type': 'application/json'
            }
            
            payload = {
                'card_number': self.card_data['card_number'].replace(' ', ''),
                'exp_month': int(self.card_data['expiration_month']),
                'exp_year': int(self.card_data['expiration_year']),
                'cvc': self.card_data['security_code']
            }
            
            response = self.session_manager.post(
                'https://api.charged.com/v1/validate_card',
                json=payload,
                headers=headers,
                timeout=15
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get('valid') or result.get('status') == 'approved':
                    return "Approved ✅"
                return "Card Declined"
            elif response.status_code == 402:
                return "Insufficient Funds"
            elif response.status_code == 403:
                return "Card Declined"
        except:
            pass
        
        return "Unable to Verify"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id in admin_users:
        keyboard = [
            [KeyboardButton("✅ Check CC"), KeyboardButton("📝 Generate License")],
            [KeyboardButton("📊 License List"), KeyboardButton("🔒 Block License")],
            [KeyboardButton("🗑️ Delete License"), KeyboardButton("🚪 Logout")]
        ]
    elif is_user_licensed(user_id):
        keyboard = [[KeyboardButton("✅ Check CC"), KeyboardButton("ℹ️ My Info")], [KeyboardButton("🔐 Admin Login")]]
    else:
        keyboard = [[KeyboardButton("🔓 Activate Code")], [KeyboardButton("🔐 Admin Login")]]
    
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    await update.message.reply_text(
        "╔════════════════════════════════════════╗\n"
        "║  🔥 BEST PREMIUM CC CHECKER BOT 🔥   ║\n"
        "║         By @AraboMardelli             ║\n"
        "╚════════════════════════════════════════╝\n\n"
        "⭐ <b>The Best Premium CC Checker</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "💎 <b>Premium Multi-Gateway Validator</b>\n"
        "✓ Stripe | ✓ Shopify | ✓ Charged\n\n"
        "🚀 <b>Welcome to Excellence!</b>\n"
        "Use the buttons below to get started!\n\n"
        "🔐 <b>Powered by:</b> Premium Gateways\n"
        "👤 <b>Creator:</b> <a href='tg://user?id=8139020487'>AraboMardelli</a>\n\n"
        "💪 The Best Solution for Your Needs! 🎯",
        parse_mode='HTML',
        reply_markup=reply_markup
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text
    
    if text == "🔐 Admin Login":
        if user_id not in admin_users:
            context.user_data['admin_attempt'] = True
            context.user_data['expecting_username'] = True
            await update.message.reply_text("👤 Enter username:")
        return
    
    if context.user_data.get('expecting_username'):
        context.user_data['admin_username'] = text
        context.user_data['expecting_username'] = False
        context.user_data['expecting_password'] = True
        await update.message.reply_text("🔑 Enter password:")
        return
    
    if context.user_data.get('expecting_password'):
        if (context.user_data.get('admin_username') == ADMIN_USERNAME and text == ADMIN_PASSWORD):
            with admin_lock:
                admin_users.add(user_id)
            add_admin_session(user_id)
            context.user_data.clear()
            await update.message.reply_text("✅ Admin login successful! 🎉")
            await start(update, context)
        else:
            context.user_data.clear()
            await update.message.reply_text("❌ Wrong username or password!")
        return
    
    if text == "🚪 Logout":
        with admin_lock:
            if user_id in admin_users:
                admin_users.discard(user_id)
        remove_admin_session(user_id)
        await update.message.reply_text("✅ Logged out!")
        await start(update, context)
        return
    
    if text == "✅ Check CC":
        with admin_lock:
            is_admin = user_id in admin_users
        if not is_admin and not is_user_licensed(user_id):
            await update.message.reply_text("❌ No active license!")
            return
        
        keyboard = [
            [KeyboardButton("🔵 Stripe")],
            [KeyboardButton("🟦 Shopify"), KeyboardButton("⚡ Charged")],
            [KeyboardButton("🔙 Back")]
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text("Select Gateway:", reply_markup=reply_markup)
        context.user_data['selecting_gateway'] = True
        return
    
    if context.user_data.get('selecting_gateway'):
        gateways = ["🔵 Stripe", "🟦 Shopify", "⚡ Charged"]
        if text in gateways:
            gateway_map = {
                "🔵 Stripe": "stripe",
                "🟦 Shopify": "shopify",
                "⚡ Charged": "charged"
            }
            context.user_data['current_gateway'] = gateway_map.get(text)
            context.user_data['selecting_gateway'] = False
            context.user_data['checking_cc'] = True
            await update.message.reply_text(f"Send me a CC or .txt file (Format: CC|MM|YYYY|CVV)\nGateway: {text}")
            return
        elif text == "🔙 Back":
            context.user_data.clear()
            await start(update, context)
            return
    
    if context.user_data.get('checking_cc'):
        cc_list = [line.strip() for line in text.split('\n') if '|' in line.strip()]
        context.user_data['checking_cc'] = False
        
        if cc_list:
            gateway = context.user_data.get('current_gateway', 'stripe')
            gateway_emoji = {'stripe': '🔵 Stripe', 'shopify': '🟦 Shopify', 'charged': '⚡ Charged'}.get(gateway, gateway)
            
            # Sende nur EINE Nachricht
            status_msg = await update.message.reply_text(
                "⏳ Starting...",
                parse_mode='HTML'
            )
            
            approved_list = []
            declined_list = []
            
            for idx, cc in enumerate(cc_list, 1):
                processor = PaymentGatewayProcessor(cc, gateway)
                result = processor.process_payment_authorization()
                
                try:
                    info = dato(cc[:6])
                except:
                    info = "No BIN data"
                
                is_approved = 'Approved ✅' in result
                
                if is_approved:
                    approved_list.append((cc, info))
                    status_text = "✅ APPROVED"
                else:
                    declined_list.append((cc, info, result))
                    status_text = "❌ DECLINED"
                
                keyboard = [
                    [InlineKeyboardButton(f"✅ APPROVED ({len(approved_list)})", callback_data="show_approved"), 
                     InlineKeyboardButton(f"❌ DECLINED ({len(declined_list)})", callback_data="show_declined")],
                    [InlineKeyboardButton("🛑 STOP", callback_data="stop_checking")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                message = (
                    f"╔═══════════════════════════════════╗\n"
                    f"║         {status_text}           ║\n"
                    f"╚═══════════════════════════════════╝\n\n"
                    f"💳 <b>Card:</b> <code>{cc}</code>\n"
                    f"🔗 <b>Gateway:</b> {gateway_emoji}\n"
                    f"📍 <b>Progress:</b> {idx}/{len(cc_list)}\n\n"
                    f"📊 <b>BIN Info:</b>\n{info}"
                )
                
                # EDIT nur die EINE Nachricht
                try:
                    await status_msg.edit_text(
                        text=message,
                        parse_mode='HTML',
                        reply_markup=reply_markup
                    )
                except:
                    pass
                
                time.sleep(0.2)
            
            context.user_data['approved_list'] = approved_list
            context.user_data['declined_list'] = declined_list
            context.user_data['gateway_emoji'] = gateway_emoji
            
            gateway = context.user_data.get('current_gateway', 'stripe')
            total_charged = len(approved_list) * 1.5 if gateway == 'charged' else 0
            
            if gateway == 'charged':
                keyboard = [
                    [InlineKeyboardButton(f"💰 CHARGED ({len(approved_list)})", callback_data="show_approved"), 
                     InlineKeyboardButton(f"❌ DECLINED ({len(declined_list)})", callback_data="show_declined")],
                    [InlineKeyboardButton("🔄 Start Over", callback_data="start_over")]
                ]
                final_message = (
                    f"✅ <b>Validation Complete!</b>\n\n"
                    f"📊 <b>Results:</b>\n"
                    f"💰 Charged: {len(approved_list)} (${total_charged:.2f})\n"
                    f"❌ Declined: {len(declined_list)}\n"
                    f"📈 Total: {len(cc_list)}\n"
                    f"🔗 Gateway: {gateway_emoji}"
                )
            else:
                keyboard = [
                    [InlineKeyboardButton(f"✅ APPROVED ({len(approved_list)})", callback_data="show_approved"), 
                     InlineKeyboardButton(f"❌ DECLINED ({len(declined_list)})", callback_data="show_declined")],
                    [InlineKeyboardButton("🔄 Start Over", callback_data="start_over")]
                ]
                final_message = (
                    f"✅ <b>Validation Complete!</b>\n\n"
                    f"📊 <b>Results:</b>\n"
                    f"💚 Approved: {len(approved_list)}\n"
                    f"❌ Declined: {len(declined_list)}\n"
                    f"📈 Total: {len(cc_list)}\n"
                    f"🔗 Gateway: {gateway_emoji}"
                )
            
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            try:
                await status_msg.edit_text(
                    text=final_message,
                    parse_mode='HTML',
                    reply_markup=reply_markup
                )
            except:
                pass
            
            context.user_data.clear()
        else:
            context.user_data['checking_cc'] = True
            await update.message.reply_text("❌ Invalid format! Use: CC|MM|YYYY|CVV")
        return
    
    if text == "🔓 Activate Code":
        await update.message.reply_text(
            "🔑 <b>Please enter your activation code:</b>\n\n"
            "Format: <code>XXXXX-XXXXX-XXXXX-XXXXX-XXXXX</code>\n\n",
            parse_mode='HTML'
        )
        context.user_data['waiting_for_key'] = True
        return
    
    if context.user_data.get('waiting_for_key'):
        key = update.message.text.strip().upper()
        success, result = activate_license(user_id, key)
        
        if success:
            expires = datetime.fromisoformat(result)
            remaining = expires - datetime.now()
            
            total_seconds = remaining.total_seconds()
            hours = int(total_seconds / 3600)
            minutes = int((total_seconds % 3600) / 60)
            
            if hours < 1:
                license_type = f"{minutes} minutes"
            elif hours < 24:
                license_type = f"{hours} hour{'s' if hours > 1 else ''}"
            elif hours < 168:
                days = hours // 24
                license_type = f"{days} day{'s' if days > 1 else ''}"
            elif hours == 999999:
                license_type = "Lifetime"
            else:
                days = hours // 24
                license_type = f"{days} day{'s' if days > 1 else ''}"
            
            expiration_str = expires.strftime('%Y-%m-%d %H:%M:%S')
            
            message = (
                f"✅ <b>Activation successful!</b> Your premium access is now active for {license_type}.\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📦 License type: {license_type}\n"
                f"⏰ Remaining time: {hours}h {minutes}m\n"
                f"📅 Expiration: {expiration_str}\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"Your license is now permanently saved and will remain active until expiry.\n\n"
                f"Upload your combo file (TXT) to start checking! 🚀"
            )
            
            await update.message.reply_text(message, parse_mode='HTML')
            
            keyboard = [[KeyboardButton("✅ Check CC"), KeyboardButton("ℹ️ My Info")]]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text("Ready to go!", reply_markup=reply_markup)
        else:
            await update.message.reply_text(f"❌ {result}")
        
        context.user_data.clear()
    
    if text == "ℹ️ My Info":
        license_info = get_user_license(user_id)
        
        if not license_info:
            await update.message.reply_text("❌ No active license found!")
            return
        
        expires = datetime.fromisoformat(license_info['expires_at'])
        remaining = expires - datetime.now()
        
        hours = int(remaining.total_seconds() / 3600)
        minutes = int((remaining.total_seconds() % 3600) / 60)
        
        message = (
            f"📋 <b>Your License Info:</b>\n\n"
            f"🔑 Key: <code>{license_info['key']}</code>\n"
            f"✅ Activated: {license_info['activated_at']}\n"
            f"⏰ Expiration: {license_info['expires_at']}\n"
            f"⏳ Remaining: {hours}h {minutes}m"
        )
        
        await update.message.reply_text(message, parse_mode='HTML')
    
    if text == "📝 Generate License":
        with admin_lock:
            is_admin = user_id in admin_users
        if is_admin:
            keyboard = [[KeyboardButton(duration)] for duration in DURATION_OPTIONS.keys()]
            keyboard.append([KeyboardButton("🔙 Back")])
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            context.user_data['generating_license'] = True
            await update.message.reply_text("Select duration:", reply_markup=reply_markup)
        return
    
    if context.user_data.get('generating_license') and text in DURATION_OPTIONS:
        hours = DURATION_OPTIONS[text]
        key = create_license(hours)
        context.user_data.clear()
        
        now = datetime.now()
        expires = now + timedelta(hours=hours)
        
        duration_text = text
        if hours == 999999:
            duration_text = "Lifetime"
        
        now_str = get_german_datetime(now)
        expires_str = get_german_datetime(expires)
        
        await update.message.reply_text(
            f"╔════════════════════════════════════════╗\n"
            f"║    🎉 LICENSE SUCCESSFULLY CREATED! 🎉 ║\n"
            f"╚════════════════════════════════════════╝\n\n"
            f"🔑 <b>License Key:</b>\n"
            f"<code>{key}</code>\n\n"
            f"⏱️ <b>Validity Period:</b>\n"
            f"📅 From: <code>{now_str}</code>\n"
            f"📅 Until: <code>{expires_str}</code>\n\n"
            f"📊 <b>Duration:</b> {duration_text}\n\n"
            f"💪 <b>Status:</b> ✅ ACTIVE & READY\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"This license is now ready for users to activate!",
            parse_mode='HTML'
        )
        await start(update, context)
        return
    
    if text == "📊 License List":
        with admin_lock:
            is_admin = user_id in admin_users
        if is_admin:
            licenses = get_all_licenses()
            
            message = "📊 <b>All Licenses:</b>\n\n"
            if not licenses:
                message += "No licenses found."
            else:
                for key, hours, is_used, used_by, created_at, blocked in licenses:
                    if blocked:
                        status = "🔴 Blocked"
                    elif not is_used:
                        status = "🟢 Active"
                    else:
                        status = f"🔵 Used by <a href='tg://user?id={used_by}'>@{used_by}</a>"
                    
                    duration_str = f"{hours}h"
                    if hours == 999999:
                        duration_str = "Lifetime"
                    
                    message += f"🔑 <code>{key}</code>\n⏱️ Duration: {duration_str}\n📌 Status: {status}\n━━━━━━━━━━\n"
            
            await update.message.reply_text(message, parse_mode='HTML')
    
    if text == "🔒 Block License":
        with admin_lock:
            is_admin = user_id in admin_users
        if is_admin:
            licenses = get_all_licenses()
            active_licenses = [lic for lic in licenses if not lic[5]]
            
            if not active_licenses:
                await update.message.reply_text("❌ No licenses to block!")
                return
            
            message = "🔒 <b>Select License to Block:</b>\n\n"
            keyboard = []
            for key, hours, is_used, used_by, created_at, blocked in active_licenses:
                status = "🟢 Active" if not is_used else f"🔵 Used by @{used_by}"
                message += f"<code>{key}</code> - {status}\n"
                keyboard.append([InlineKeyboardButton(f"🔒 {key[:10]}...", callback_data=f"block_{key}")])
            
            keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="cancel_action")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(message, parse_mode='HTML', reply_markup=reply_markup)
    
    if text == "🗑️ Delete License":
        with admin_lock:
            is_admin = user_id in admin_users
        if is_admin:
            licenses = get_all_licenses()
            
            if not licenses:
                await update.message.reply_text("❌ No licenses to delete!")
                return
            
            message = "🗑️ <b>Select License to Delete:</b>\n\n"
            keyboard = []
            for key, hours, is_used, used_by, created_at, blocked in licenses:
                if blocked:
                    status = "🔴 Blocked"
                elif not is_used:
                    status = "🟢 Active"
                else:
                    status = f"🔵 Used by @{used_by}"
                message += f"<code>{key}</code> - {status}\n"
                keyboard.append([InlineKeyboardButton(f"🗑️ {key[:10]}...", callback_data=f"delete_{key}")])
            
            keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="cancel_action")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(message, parse_mode='HTML', reply_markup=reply_markup)

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id not in admin_users and not is_user_licensed(user_id):
        await update.message.reply_text("❌ No active license!")
        return
    
    document = update.message.document
    
    if not document.file_name.endswith('.txt'):
        await update.message.reply_text("❌ Please send only .txt files!")
        return
    
    file = await context.bot.get_file(document.file_id)
    file_path = f"temp_{document.file_id}.txt"
    await file.download_to_drive(file_path)
    
    try:
        with open(file_path, 'r') as f:
            lines = [line.strip() for line in f.readlines() if line.strip() and '|' in line.strip()]
        
        if not lines:
            await update.message.reply_text("❌ No valid CCs found in file (Format: CC|MM|YYYY|CVV)!")
            return
        
        with admin_lock:
            is_admin = user_id in admin_users
        
        gateway = context.user_data.get('current_gateway', 'stripe')
        gateway_emoji = {'stripe': '🔵 Stripe', 'shopify': '🟦 Shopify', 'charged': '⚡ Charged'}.get(gateway, gateway)
        
        status_msg = await update.message.reply_text(
            "⏳ Starting...",
            parse_mode='HTML'
        )
        
        approved_list = []
        declined_list = []
        
        for idx, cc in enumerate(lines, 1):
            processor = PaymentGatewayProcessor(cc, gateway)
            result = processor.process_payment_authorization()
            
            try:
                info = dato(cc[:6])
            except:
                info = "No BIN data"
            
            is_approved = 'Approved ✅' in result
            
            if is_approved:
                approved_list.append((cc, info))
                status_text = "✅ APPROVED"
            else:
                declined_list.append((cc, info, result))
                status_text = "❌ DECLINED"
            
            keyboard = [
                [InlineKeyboardButton(f"✅ APPROVED ({len(approved_list)})", callback_data="show_approved"), 
                 InlineKeyboardButton(f"❌ DECLINED ({len(declined_list)})", callback_data="show_declined")],
                [InlineKeyboardButton("🛑 STOP", callback_data="stop_checking")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            message = (
                f"╔═══════════════════════════════════╗\n"
                f"║         {status_text}           ║\n"
                f"╚═══════════════════════════════════╝\n\n"
                f"💳 <b>Card:</b> <code>{cc}</code>\n"
                f"🔗 <b>Gateway:</b> {gateway_emoji}\n"
                f"📍 <b>Progress:</b> {idx}/{len(lines)}\n\n"
                f"📊 <b>BIN Info:</b>\n{info}"
            )
            
            try:
                await status_msg.edit_text(
                    text=message,
                    parse_mode='HTML',
                    reply_markup=reply_markup
                )
            except:
                pass
            
            time.sleep(0.2)
        
        context.user_data['approved_list'] = approved_list
        context.user_data['declined_list'] = declined_list
        context.user_data['gateway_emoji'] = gateway_emoji
        
        total_charged = len(approved_list) * 1.5 if gateway == 'charged' else 0
        
        if gateway == 'charged':
            keyboard = [
                [InlineKeyboardButton(f"💰 CHARGED ({len(approved_list)})", callback_data="show_approved"), 
                 InlineKeyboardButton(f"❌ DECLINED ({len(declined_list)})", callback_data="show_declined")],
                [InlineKeyboardButton("🔄 Start Over", callback_data="start_over")]
            ]
            final_message = (
                f"✅ <b>Validation Complete!</b>\n\n"
                f"📊 <b>Results:</b>\n"
                f"💰 Charged: {len(approved_list)} (${total_charged:.2f})\n"
                f"❌ Declined: {len(declined_list)}\n"
                f"📈 Total: {len(lines)}\n"
                f"🔗 Gateway: {gateway_emoji}"
            )
        else:
            keyboard = [
                [InlineKeyboardButton(f"✅ APPROVED ({len(approved_list)})", callback_data="show_approved"), 
                 InlineKeyboardButton(f"❌ DECLINED ({len(declined_list)})", callback_data="show_declined")],
                [InlineKeyboardButton("🔄 Start Over", callback_data="start_over")]
            ]
            final_message = (
                f"✅ <b>Validation Complete!</b>\n\n"
                f"📊 <b>Results:</b>\n"
                f"💚 Approved: {len(approved_list)}\n"
                f"❌ Declined: {len(declined_list)}\n"
                f"📈 Total: {len(lines)}\n"
                f"🔗 Gateway: {gateway_emoji}"
            )
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        try:
            await status_msg.edit_text(
                text=final_message,
                parse_mode='HTML',
                reply_markup=reply_markup
            )
        except:
            pass
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

async def handle_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    
    if query.data == "mark_approved":
        await query.answer("✅ Marked as APPROVED", show_alert=False)
        return
    
    if query.data == "mark_declined":
        await query.answer("❌ Marked as DECLINED", show_alert=False)
        return
    
    if query.data == "stop_checking":
        context.user_data.clear()
        await query.edit_message_text("🛑 <b>Checking Stopped!</b>", parse_mode='HTML')
        return
    
    if query.data == "show_approved":
        approved_list = context.user_data.get('approved_list', [])
        gateway_emoji = context.user_data.get('gateway_emoji', '🔵 Stripe')
        gateway = context.user_data.get('current_gateway', 'stripe')
        
        if not approved_list:
            await query.answer("Keine gültigen Karten gefunden!", show_alert=True)
            return
        
        total_charged = len(approved_list) * 1.5 if gateway == 'charged' else 0
        
        if gateway == 'charged':
            title = f"💰 <b>Alle Charged Cards ({len(approved_list)}) - ${total_charged:.2f}:</b>"
        else:
            title = f"✅ <b>Alle Approved Cards ({len(approved_list)}):</b>"
        
        message = title + "\n\n"
        for idx, (cc, info) in enumerate(approved_list, 1):
            message += f"{idx}️⃣ 💳 <code>{cc}</code>\n"
            message += f"   📍 {info}\n"
            if gateway == 'charged':
                message += f"   💰 +$1.50\n"
            message += "   ━━━━━━━━━━━━━━━━━━\n\n"
        
        message += f"🔗 <b>Gateway:</b> {gateway_emoji}\n"
        message += f"📊 <b>Gesamt:</b> {len(approved_list)} {'Charged' if gateway == 'charged' else 'Approved'}"
        
        await query.answer()
        await update.callback_query.message.reply_text(message, parse_mode='HTML')
        return
    
    if query.data == "show_declined":
        declined_list = context.user_data.get('declined_list', [])
        gateway_emoji = context.user_data.get('gateway_emoji', '🔵 Stripe')
        
        if not declined_list:
            await query.answer("Keine declined Karten gefunden!", show_alert=True)
            return
        
        message = f"❌ <b>Alle Declined Cards ({len(declined_list)}):</b>\n\n"
        for idx, (cc, info, result) in enumerate(declined_list, 1):
            message += f"{idx}️⃣ 💳 <code>{cc}</code>\n"
            message += f"   ❌ {result}\n"
            message += f"   📍 {info}\n"
            message += "   ━━━━━━━━━━━━━━━━━━\n\n"
        
        message += f"🔗 <b>Gateway:</b> {gateway_emoji}\n"
        message += f"📊 <b>Gesamt Declined:</b> {len(declined_list)}"
        
        await query.answer()
        await update.callback_query.message.reply_text(message, parse_mode='HTML')
        return
    
    if query.data == "start_over":
        context.user_data.clear()
        keyboard = [
            [KeyboardButton("🔵 Stripe")],
            [KeyboardButton("🟦 Shopify"), KeyboardButton("⚡ Charged")],
            [KeyboardButton("🔙 Back")]
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await query.edit_message_text("🔄 Select Gateway für neuen Check:", parse_mode='HTML')
        await update.callback_query.message.reply_text("Select Gateway:", reply_markup=reply_markup)
        context.user_data['selecting_gateway'] = True
        return
    
    with admin_lock:
        is_admin = user_id in admin_users
    
    if not is_admin and query.data not in ["mark_approved", "mark_declined", "stop_checking"]:
        await query.answer("❌ Admin access only!", show_alert=True)
        return
    
    if query.data == "cancel_action":
        await query.edit_message_text("❌ Cancelled!")
        return
    
    if query.data.startswith("block_"):
        key = query.data.replace("block_", "")
        block_license(key)
        await query.edit_message_text(f"✅ <b>License Blocked!</b>\n<code>{key}</code>", parse_mode='HTML')
    
    elif query.data.startswith("delete_"):
        key = query.data.replace("delete_", "")
        delete_license(key)
        await query.edit_message_text(f"✅ <b>License Deleted!</b>\n<code>{key}</code>", parse_mode='HTML')

def main():
    print(pyfiglet.figlet_format('Arabo Bot'))
    print("🤖 CC Checker Telegram Bot with License System starting...\n")
    
    token = os.getenv('TELEGRAM_BOT_TOKEN')
    if not token:
        token = input("Enter your Telegram Bot Token: ").strip()
    
    if not token:
        print("❌ No token available!")
        return
    
    app = Application.builder().token(token).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(handle_button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.Document.TEXT, handle_document))
    
    print("✅ Bot running with License System!\n")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
