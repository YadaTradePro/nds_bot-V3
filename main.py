# main.py

"""
NDS Trading Bot Pro - Main Entry Point
نسخه یکپارچه با استفاده کامل از config/settings.py
"""

import sys
import os
import time
import signal
import atexit
import logging
from datetime import datetime, timedelta
from pathlib import Path
import importlib.util

# ==================== تنظیمات اولیه سیستم ====================
# ۱. تنظیم global bot_state برای دسترسی از signal_handler
bot_state_global = None

# ۲. تنظیمات encoding برای ویندوز (قبل از هر چیز)
if os.name == 'nt':
    # تغییر کدپیج کنسول به UTF-8
    os.system('chcp 65001 > nul')
    
    # پیکربندی stdout و stderr برای UTF-8
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except (AttributeError, Exception):
        # جایگزین برای پایتون قدیمی
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# ==================== تابع signal handler ====================
def signal_handler(sig, frame):
    """مدیریت سیگنال Ctrl+C"""
    print(f"\n{'🛑' * 20}")
    print("دریافت سیگنال توقف")
    print(f"{'🛑' * 20}")
    if bot_state_global:
        bot_state_global.running = False

# ==================== تنظیم مسیرهای پروژه ====================
project_root = Path(__file__).parent
config_path = project_root / "config"

# اضافه کردن مسیرهای مختلف برای یافتن ماژول‌ها
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "src"))
sys.path.insert(0, str(project_root / "src" / "trading_bot"))
sys.path.insert(0, str(project_root / "core"))

if config_path.exists():
    sys.path.insert(0, str(config_path))

# ==================== بارگذاری تنظیمات از config ====================
try:
    from config.settings import config
    print(f"✅ تنظیمات از config/settings.py بارگیری شد")
    
    # نمایش خلاصه تنظیمات
    config.print_summary()
    
    # دسترسی مستقیم به تنظیمات
    SYMBOL = config.get('SYMBOL', "XAUUSD!")
    TIMEFRAME = config.get('TIMEFRAME', "M15")
    RISK_PERCENT = config.get('RISK_PERCENT', 2.0)
    MIN_CONFIDENCE = config.get('MIN_CONFIDENCE', 35.0)
    ANALYSIS_INTERVAL_MINUTES = config.get('ANALYSIS_INTERVAL_MINUTES', 5)
    BARS_TO_FETCH = config.get('BARS_TO_FETCH', 3200)
    MODE = config.get('MODE', "live")
    ENABLE_AUTO_TRADING = config.get('ENABLE_AUTO_TRADING', True)
    ENABLE_RISK_MANAGER = config.get('ENABLE_RISK_MANAGER', True)
    ENABLE_DRY_RUN = config.get('ENABLE_DRY_RUN', False)
    LOG_LEVEL = config.get('LOG_LEVEL', "INFO")
    
    print(f"\n🎯 تنظیمات اصلی:")
    print(f"   نماد: {SYMBOL}")
    print(f"   تایم‌فریم: {TIMEFRAME}")
    print(f"   ریسک: {RISK_PERCENT}%")
    print(f"   حداقل اعتماد: {MIN_CONFIDENCE}%")
    print(f"   حالت اجرا: {MODE}")
    
except ImportError as e:
    print(f"❌ خطا در بارگذاری config: {e}")
    sys.exit(1)

# ==================== تنظیم لاگ‌گیری یکپارچه ====================
log_level_map = {
    'DEBUG': logging.DEBUG,
    'INFO': logging.INFO,
    'WARNING': logging.WARNING,
    'ERROR': logging.ERROR,
    'CRITICAL': logging.CRITICAL
}

# پیکربندی logging با encoding صحیح
def setup_logging():
    """تنظیمات یکپارچه logging برای کل پروژه"""
    
    # حذف همه handlers موجود
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
    
    # تنظیم formatter
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
    # File handler با UTF-8
    file_handler = logging.FileHandler(
        config.get('DEBUG_LOG_FILE', 'debug.log'), 
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    
    # Stream handler با UTF-8
    class SafeStreamHandler(logging.StreamHandler):
        """Handler ایمن برای ویندوز با UTF-8"""
        def __init__(self, stream=None):
            super().__init__(stream)
        
        def emit(self, record):
            try:
                msg = self.format(record)
                stream = self.stream
                stream.write(msg + self.terminator)
                self.flush()
            except UnicodeEncodeError:
                # اگر خطای encoding داشت، ایموجی‌ها را حذف کن
                try:
                    msg = self.format(record)
                    import re
                    msg_clean = re.sub(r'[^\x00-\x7F]+', '', msg)
                    stream = self.stream
                    stream.write(msg_clean + self.terminator)
                    self.flush()
                except:
                    self.handleError(record)
            except:
                self.handleError(record)
    
    stream_handler = SafeStreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    
    # تنظیم level و اضافه کردن handlers
    logging.root.setLevel(log_level_map.get(LOG_LEVEL, logging.INFO))
    logging.root.addHandler(file_handler)
    logging.root.addHandler(stream_handler)

# فراخوانی تنظیمات logging
setup_logging()
logger = logging.getLogger(__name__)

# ==================== ایمپورت ماژول‌ها ====================
def import_module_safely(module_name, from_paths):
    """ایمپورت امن ماژول از مسیرهای مختلف"""
    for base_path in from_paths:
        try:
            # ساختار src.trading_bot.module
            module_full_name = f"{base_path}.{module_name}"
            module = __import__(module_full_name, fromlist=[module_name])
            print(f"✅ {module_name} از {base_path} بارگیری شد")
            return module
        except ImportError:
            try:
                # ساختار ساده‌تر
                module_path = str(project_root / base_path / f"{module_name}.py")
                if os.path.exists(module_path):
                    spec = importlib.util.spec_from_file_location(module_name, module_path)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    sys.modules[module_name] = module
                    print(f"✅ {module_name} از {module_path} بارگیری شد")
                    return module
            except Exception:
                continue
    return None

# لیست مسیرهای ممکن برای ماژول‌ها
possible_paths = ['src.trading_bot', 'core', 'trading_bot']

# ایمپورت ماژول‌های اصلی
MT5Client_module = import_module_safely('mt5_client', possible_paths)
GoldNDSAnalyzer_module = import_module_safely('nds_analysis', possible_paths)
RiskManager_module = import_module_safely('risk_manager', possible_paths)

if not all([MT5Client_module, GoldNDSAnalyzer_module, RiskManager_module]):
    print("❌ ماژول‌های اصلی پیدا نشدند. ساختار پروژه را بررسی کنید.")
    sys.exit(1)

MT5Client = MT5Client_module.MT5Client
GoldNDSAnalyzer = GoldNDSAnalyzer_module.GoldNDSAnalyzer
RiskManager = RiskManager_module.RiskManager

# ایمپورت تابع analyze_gold_market
try:
    from src.trading_bot.nds_analysis import analyze_gold_market
    print("✅ تابع analyze_gold_market بارگیری شد")
except ImportError:
    try:
        from core.nds_analysis import analyze_gold_market
        print("✅ تابع analyze_gold_market از core بارگیری شد")
    except ImportError:
        print("⚠️ تابع analyze_gold_market پیدا نشد")

# ==================== کلاس وضعیت ربات ====================
class BotState:
    """مدیریت وضعیت ربات"""
    
    def __init__(self):
        self.running = True
        self.paused = False
        self.analysis_count = 0
        self.trade_count = 0
        self.successful_trades = 0
        self.failed_trades = 0
        self.total_profit = 0.0
        self.start_time = datetime.now()
        self.last_analysis = None
        self.consecutive_losses = 0
        self.daily_pnl = 0.0
        self.active_positions = []
        
    def add_trade(self, success: bool, profit: float = 0.0):
        """ثبت معامله"""
        self.trade_count += 1
        if success:
            self.successful_trades += 1
        else:
            self.failed_trades += 1
            self.consecutive_losses += 1
        
        self.daily_pnl += profit
        self.total_profit += profit
        
        if success and self.consecutive_losses > 0:
            self.consecutive_losses = 0
    
    def get_statistics(self) -> dict:
        """دریافت آمار ربات"""
        runtime = datetime.now() - self.start_time
        
        stats = {
            'runtime_seconds': runtime.total_seconds(),
            'analysis_count': self.analysis_count,
            'trade_count': self.trade_count,
            'successful_trades': self.successful_trades,
            'failed_trades': self.failed_trades,
            'success_rate': (self.successful_trades / self.trade_count * 100) if self.trade_count > 0 else 0,
            'total_profit': self.total_profit,
            'daily_pnl': self.daily_pnl,
            'consecutive_losses': self.consecutive_losses,
            'active_positions': len(self.active_positions)
        }
        return stats

# ==================== توابع کمکی ====================
def print_banner():
    """چاپ بنر خوش‌آمدگویی"""
    print("\n" + "="*70)
    print("🎯 NDS Trading Bot Pro - نسخه ساختار یافته")
    print("="*70)
    print(f"📅 تاریخ: {datetime.now().strftime('%Y-%m-%d')}")
    print(f"⏰ زمان شروع: {datetime.now().strftime('%H:%M:%S')}")
    print(f"{'='*70}")
    print(f"📊 نماد: {SYMBOL}")
    print(f"⏱️  تایم‌فریم: {TIMEFRAME}")
    print(f"💰 ریسک: {RISK_PERCENT}%")
    print(f"🎯 حداقل اعتماد: {MIN_CONFIDENCE}%")
    print(f"🤖 حالت: {MODE}")
    print(f"{'='*70}")

def print_help():
    """چاپ راهنمای دستورات"""
    print("\n🎮 دستورات کنترل:")
    print("   Q : خروج")
    print("   P : توقف/ادامه")
    print("   S : نمایش وضعیت")
    print("   C : تغییر تنظیمات")
    print("   T : تغییر حالت معامله")
    print("   R : تغییر حالت ریسک")
    print("   D : تغییر حالت آزمایشی")
    print("   H : نمایش راهنما")
    print("="*70)

def get_user_input(prompt: str, default: str = "") -> str:
    """دریافت ورودی از کاربر"""
    try:
        if default:
            user_input = input(f"{prompt} [{default}]: ").strip()
            return user_input if user_input else default
        else:
            return input(f"{prompt}: ").strip()
    except (KeyboardInterrupt, EOFError):
        return ""

def update_config_interactive():
    """به‌روزرسانی تنظیمات به صورت تعاملی"""
    print("\n⚙️  به‌روزرسانی تنظیمات:")
    
    settings_to_update = {
        '1': ('RISK_PERCENT', 'درصد ریسک هر معامله', 'float'),
        '2': ('MIN_CONFIDENCE', 'حداقل اعتماد سیگنال (%)', 'float'),
        '3': ('ANALYSIS_INTERVAL_MINUTES', 'فاصله تحلیل (دقیقه)', 'int'),
        '4': ('ENABLE_AUTO_TRADING', 'فعال کردن معاملات خودکار', 'bool'),
        '5': ('ENABLE_DRY_RUN', 'فعال کردن حالت آزمایشی', 'bool'),
        '6': ('SYMBOL', 'نماد معاملاتی', 'str'),
        '7': ('TIMEFRAME', 'تایم‌فریم', 'str'),
    }
    
    print("گزینه‌ها:")
    for key, (setting_key, description, _) in settings_to_update.items():
        current_value = config.get(setting_key, 'N/A')
        print(f"   {key}: {description} (فعلی: {current_value})")
    
    print("   0: بازگشت")
    
    choice = get_user_input("\nانتخاب کنید", "0")
    
    if choice in settings_to_update:
        setting_key, description, setting_type = settings_to_update[choice]
        current_value = config.get(setting_key, '')
        
        if setting_type == 'bool':
            new_value = not bool(current_value)
            config.update_setting(setting_key, new_value)
            status = "فعال" if new_value else "غیرفعال"
            print(f"✅ {description} {status} شد")
            
        else:
            new_value = get_user_input(f"مقدار جدید برای {description}", str(current_value))
            
            if new_value:
                try:
                    if setting_type == 'float':
                        new_value = float(new_value)
                    elif setting_type == 'int':
                        new_value = int(new_value)
                    
                    config.update_setting(setting_key, new_value)
                    print(f"✅ {description} به {new_value} تغییر یافت")
                except ValueError:
                    print("❌ مقدار وارد شده معتبر نیست")
    
    elif choice != '0':
        print("❌ انتخاب نامعتبر")

# ==================== تابع اصلی ربات ====================
class NDSBot:
    """کلاس اصلی ربات NDS"""
    
    def __init__(self):
        global bot_state_global
        self.bot_state = BotState()
        bot_state_global = self.bot_state  # برای دسترسی global
        self.mt5_client = None
        self.analyzer = None
        self.risk_manager = None
        self.config = config
        self.analyzer_config = None
        
    def initialize(self) -> bool:
        """مقداردهی اولیه ربات"""
        print("\n🔧 در حال راه‌اندازی ربات...")
        
        try:
            # 1. ایجاد MT5 Client
            if self.mt5_client is None:
                self.mt5_client = MT5Client()
            
            # 2. اتصال به MT5
            print("🔗 اتصال به MT5...")
            
            credentials = config.get_mt5_credentials()
            if not credentials or not all(k in credentials for k in ['login', 'password', 'server']):
                print("❌ اطلاعات حساب MT5 پیدا نشد")
                
                credentials = {
                    'login': get_user_input("شماره حساب MT5"),
                    'password': get_user_input("رمز عبور MT5"),
                    'server': get_user_input("سرور MT5", "ICMarkets-Demo"),
                    'mt5_path': get_user_input("مسیر MT5", r"C:\Program Files\MetaTrader 5\terminal64.exe")
                }
                
                if not all(credentials.values()):
                    print("❌ اطلاعات حساب ناقص است")
                    return False
                
                config.save_mt5_credentials(credentials)
            
            self.mt5_client.login = int(credentials['login'])
            self.mt5_client.password = credentials['password']
            self.mt5_client.server = credentials['server']
            
            if not self.mt5_client.connect():
                print("❌ اتصال به MT5 ناموفق")
                return False
            
            print("✅ اتصال به MT5 موفقیت‌آمیز")
            
            account_info = self.mt5_client.get_account_info()
            if account_info:
                print(f"📊 حساب: {account_info['login']}")
                print(f"💰 موجودی: ${account_info['balance']:,.2f}")
                print(f"💵 اکوئیتی: ${account_info['equity']:,.2f}")
                config.update_setting('ACCOUNT_BALANCE', account_info['equity'])
            
            # 3. آماده‌سازی تنظیمات تحلیل‌گر
            print("🧠 آماده‌سازی تنظیمات تحلیل‌گر...")
            try:
                if hasattr(config, 'get_analyzer_settings'):
                    self.analyzer_config = config.get_analyzer_settings()
                elif hasattr(config, 'settings'):
                    self.analyzer_config = config.settings.copy()
                else:
                    self.analyzer_config = {}
                
                essential_analyzer_settings = {
                    'min_atr_distance_multiplier': config.get('MIN_ATR_DISTANCE_MULTIPLIER', 1.5),
                    'atr_window': config.get('ATR_WINDOW', 14),
                    'swing_period': config.get('SWING_PERIOD', 7),
                    'adx_window': config.get('ADX_WINDOW', 14),
                    'fvg_min_size_multiplier': config.get('FVG_MIN_SIZE_MULTIPLIER', 0.25)
                }
                
                for key, value in essential_analyzer_settings.items():
                    if key not in self.analyzer_config:
                        self.analyzer_config[key] = value
                
                self.analyzer = None
                print(f"✅ تنظیمات تحلیل‌گر آماده شد ({len(self.analyzer_config)} تنظیم)")
                
            except Exception as e:
                print(f"⚠️ خطا در آماده‌سازی تنظیمات تحلیل‌گر: {e}")
                self.analyzer_config = {}
                self.analyzer = None
            
            # 4. ایجاد مدیر ریسک
            print("🛡️ ایجاد مدیر ریسک...")
            try:
                risk_config = {}
                
                if hasattr(config, 'settings'):
                    risk_config.update(config.settings)
                elif hasattr(config, 'get_all_settings'):
                    risk_config.update(config.get_all_settings())
                
                essential_risk_settings = {
                    'RISK_PERCENT': config.get('RISK_PERCENT', 2.0),
                    'MIN_CONFIDENCE': config.get('MIN_CONFIDENCE', 35.0),
                    'MAX_POSITIONS': config.get('MAX_POSITIONS', 2),
                    'MAX_DAILY_RISK_PERCENT': config.get('MAX_DAILY_RISK_PERCENT', 3.0),
                    'MIN_STOP_DISTANCE': config.get('MIN_STOP_DISTANCE', 1.0),
                    'MAX_LOT_SIZE': config.get('MAX_LOT_SIZE', 10.0),
                    'SESSION_RISK_ADJUSTMENT': config.get('SESSION_RISK_ADJUSTMENT', {
                        'LONDON': 1.2, 'OVERLAP': 1.5, 'NEW_YORK': 1.3, 'ASIA': 0.8, 'OTHER': 0.6
                    })
                }
                
                for key, value in essential_risk_settings.items():
                    if key not in risk_config:
                        risk_config[key] = value
                
                self.risk_manager = RiskManager(config=risk_config)
                print(f"✅ RiskManager با {len(risk_config)} تنظیم ایجاد شد")
                
            except Exception as e:
                print(f"❌ خطا در ایجاد RiskManager: {e}")
                return False
            
            print("✅ ربات با موفقیت راه‌اندازی شد")
            return True
            
        except Exception as e:
            print(f"❌ خطا در راه‌اندازی ربات: {e}")
            import traceback
            traceback.print_exc()
            
            if self.mt5_client:
                try:
                    self.mt5_client.disconnect()
                except:
                    pass
            
            return False
    
    def run_analysis_cycle(self, cycle_number: int):
        """اجرای یک سیکل تحلیل"""
        print(f"\n{'='*60}")
        print(f"🔄 سیکل تحلیل #{cycle_number}")
        print(f"⏰ زمان: {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*60}")
        
        try:
            print(f"\n📥 دریافت داده‌های {SYMBOL}...")
            bars_to_fetch = config.get('BARS_TO_FETCH', 3200)
            
            df = self.mt5_client.get_historical_data(
                symbol=SYMBOL,
                timeframe=TIMEFRAME,
                bars=bars_to_fetch
            )
            
            if df is None or len(df) < 100:
                print("❌ داده کافی دریافت نشد")
                return
            
            print(f"✅ {len(df)} کندل دریافت شد")
            print(f"📊 قیمت جاری: ${df['close'].iloc[-1]:.2f}")
            
            print(f"\n🧠 اجرای تحلیل NDS...")
            
            # یکپارچه‌سازی تحلیل: استفاده از تحلیل‌گر موجود یا ایجاد جدید
            if self.analyzer is None:
                try:
                    self.analyzer = GoldNDSAnalyzer(df=df, config=self.analyzer_config)
                    print(f"✅ GoldNDSAnalyzer با {len(df)} کندل ایجاد شد")
                except Exception as e:
                    print(f"❌ خطا در ایجاد تحلیل‌گر: {e}")
                    return
            
            # استفاده از تابع analyze_gold_market برای تحلیل یکپارچه
            try:
                result = analyze_gold_market(
                    dataframe=df,
                    config=self.analyzer_config,
                    timeframe=TIMEFRAME
                )
            except Exception as e:
                print(f"❌ خطا در اجرای تحلیل: {e}")
                return
            
            if not result:
                print("❌ تحلیل ناموفق بود")
                return
            
            self.display_results(result)
            
            signal = result.get('signal', 'NEUTRAL')
            confidence = result.get('confidence', 0)
            
            self.bot_state.analysis_count += 1
            self.bot_state.last_analysis = datetime.now()
            
            if (signal != 'NEUTRAL' and 
                confidence >= config.get('MIN_CONFIDENCE', 35) and
                config.get('ENABLE_AUTO_TRADING', True)):
                
                print(f"\n🎯 سیگنال معاملاتی شناسایی شد!")
                print(f"   سیگنال: {signal}")
                print(f"   اعتماد: {confidence}%")
                
                if not config.get('ENABLE_DRY_RUN', False):
                    trade_success = self.execute_trade(result)
                    if trade_success:
                        print("✅ معامله با موفقیت اجرا شد")
                else:
                    print("🔧 حالت آزمایشی - معامله اجرا نمی‌شود")
            
        except Exception as e:
            print(f"❌ خطا در سیکل تحلیل: {e}")
            import traceback
            traceback.print_exc()
    
    def display_results(self, result: dict):
        """نمایش نتایج تحلیل"""
        if not result:
            return
        
        print(f"\n📊 نتایج تحلیل:")
        print(f"   سیگنال: {result.get('signal', 'NEUTRAL')}")
        print(f"   اعتماد: {result.get('confidence', 0)}%")
        print(f"   امتیاز: {result.get('score', 0)}/100")
        
        atr_sources = [
            result.get('atr'),
            result.get('atr_value'),
            result.get('indicators', {}).get('atr'),
            result.get('market_analysis', {}).get('atr'),
            result.get('analysis_details', {}).get('atr')
        ]
        
        for atr in atr_sources:
            if atr and atr > 0:
                print(f"   ATR: ${atr:.2f}")
                break
        
        reasons = result.get('reasons', [])
        if reasons:
            print(f"\n📈 دلایل:")
            for i, reason in enumerate(reasons[:3], 1):
                print(f"   {i}. {reason}")
        
        if result.get('entry_price'):
            print(f"\n💰 پارامترهای ورود:")
            print(f"   قیمت ورود: ${result.get('entry_price'):.2f}")
            print(f"   استاپ لاس: ${result.get('stop_loss', 0):.2f}")
            print(f"   تیک پروفیت: ${result.get('take_profit', 0):.2f}")
            
            rr = result.get('risk_reward_ratio')
            if rr:
                print(f"   نسبت ریسک/پاداش: {rr}:1")
    
    def execute_trade(self, signal_data: dict) -> bool:
        """اجرای معامله"""
        try:
            if signal_data.get('atr'):
                print(f"📈 ATR معامله: ${signal_data.get('atr'):.2f}")
            
            account_equity = config.get('ACCOUNT_BALANCE', 1000)
            position_params = self.risk_manager.calculate_position_size(
                account_equity=account_equity,
                entry_price=signal_data['entry_price'],
                stop_loss=signal_data['stop_loss'],
                take_profit=signal_data['take_profit'],
                signal_confidence=signal_data.get('confidence', 50)
            )
            
            if not position_params.validation_passed:
                print(f"❌ محاسبه حجم ناموفق: {position_params.warnings}")
                return False
            
            if position_params.lot_size <= 0:
                print("❌ حجم معامله صفر یا منفی محاسبه شد")
                return False
            
            order_result = self.mt5_client.send_order(
                symbol=SYMBOL,
                order_type=signal_data['signal'],
                volume=position_params.lot_size,
                stop_loss=signal_data['stop_loss'],
                take_profit=signal_data['take_profit']
            )
            
            if order_result:
                print(f"✅ سفارش ارسال شد - حجم: {position_params.lot_size:.2f} لات")
                self.bot_state.add_trade(success=True)
                self.risk_manager.add_position(position_params.lot_size)
                return True
            else:
                print("❌ ارسال سفارش ناموفق بود")
                self.bot_state.add_trade(success=False)
                return False
                
        except Exception as e:
            print(f"❌ خطا در اجرای معامله: {e}")
            self.bot_state.add_trade(success=False)
            return False
    
    def run(self):
        """شروع حلقه اصلی ربات"""
        print_banner()
        print_help()
        
        signal.signal(signal.SIGINT, signal_handler)
        atexit.register(self.cleanup)
        
        if not self.initialize():
            print("❌ راه‌اندازی ربات ناموفق بود")
            return
        
        cycle_number = 0
        
        try:
            while self.bot_state.running:
                cycle_number += 1
                
                if not self.bot_state.paused:
                    self.run_analysis_cycle(cycle_number)
                
                if self.bot_state.running and not self.bot_state.paused:
                    wait_time = config.get('ANALYSIS_INTERVAL_MINUTES', 5) * 60
                    
                    print(f"\n⏳ تحلیل بعدی در {config.get('ANALYSIS_INTERVAL_MINUTES', 5)} دقیقه...")
                    print("   (فشار دهید: P=توقف, S=وضعیت, Q=خروج)")
                    
                    self.wait_with_controls(wait_time)
                
                while self.bot_state.paused and self.bot_state.running:
                    print("\n⏸️  ربات متوقف شده")
                    print("   P=ادامه, Q=خروج, C=تنظیمات")
                    
                    action = self.get_user_action()
                    
                    if action == 'pause':
                        self.bot_state.paused = False
                        print("▶️  ربات ادامه یافت")
                    elif action == 'quit':
                        self.bot_state.running = False
                        break
                    elif action == 'config':
                        update_config_interactive()
                    else:
                        time.sleep(0.5)
        
        except KeyboardInterrupt:
            print("\n\n🛑 توقف توسط کاربر")
        finally:
            self.cleanup()
            self.print_summary()
    
    def wait_with_controls(self, wait_seconds: int):
        """انتظار با امکان کنترل کاربر"""
        end_time = time.time() + wait_seconds
        last_displayed = -1
        
        while time.time() < end_time and self.bot_state.running:
            remaining = int(end_time - time.time())
            
            if (remaining <= 60 or remaining % 60 == 0) and remaining > 0 and remaining != last_displayed:
                minutes = remaining // 60
                seconds = remaining % 60
                print(f"   ⏳ باقی‌مانده: {minutes}:{seconds:02d}")
                last_displayed = remaining
            
            action = self.get_user_action(timeout=1)
            
            if action:
                self.handle_user_action(action)
                if action in ['quit', 'skip']:
                    break
            
            time.sleep(0.1)
    
    def get_user_action(self, timeout: float = 0.1) -> str:
        """دریافت عمل کاربر با msvcrt برای ویندوز"""
        try:
            if os.name == 'nt':  # ویندوز
                import msvcrt
                import threading
                
                # استفاده از threading برای non-blocking input
                key_pressed = [None]
                
                def check_key():
                    if msvcrt.kbhit():
                        key = msvcrt.getch()
                        if key:
                            key_pressed[0] = key.decode('utf-8', errors='ignore').lower()
                
                # اجرای چک در یک thread جداگانه
                key_thread = threading.Thread(target=check_key)
                key_thread.daemon = True
                key_thread.start()
                key_thread.join(timeout=timeout)
                
                key = key_pressed[0]
            else:  # لینوکس/مک
                import select
                if select.select([sys.stdin], [], [], timeout)[0]:
                    key = sys.stdin.read(1).lower()
                else:
                    key = None
            
            if key:
                key_map = {
                    'q': 'quit',
                    'p': 'pause',
                    's': 'status',
                    'c': 'config',
                    't': 'toggle_trading',
                    'r': 'toggle_risk',
                    'd': 'toggle_dry_run',
                    'k': 'skip',
                    'h': 'help'
                }
                return key_map.get(key, '')
        except Exception as e:
            logger.debug(f"خطا در دریافت ورودی کاربر: {e}")
        
        return ''
    
    def handle_user_action(self, action: str):
        """مدیریت عمل کاربر"""
        action_handlers = {
            'quit': lambda: setattr(self.bot_state, 'running', False) or print("\n👋 درخواست خروج"),
            'pause': lambda: (
                setattr(self.bot_state, 'paused', not self.bot_state.paused),
                print(f"\n⏸️  ربات {'متوقف شد' if self.bot_state.paused else 'ادامه یافت'}")
            ),
            'status': self.print_status,
            'config': update_config_interactive,
            'toggle_trading': lambda: (
                config.update_setting('ENABLE_AUTO_TRADING', not config.get('ENABLE_AUTO_TRADING', True)),
                print(f"\n🤖 معاملات خودکار {'فعال' if not config.get('ENABLE_AUTO_TRADING', True) else 'غیرفعال'} شد")
            ),
            'toggle_risk': lambda: (
                config.update_setting('ENABLE_RISK_MANAGER', not config.get('ENABLE_RISK_MANAGER', True)),
                print(f"\n🛡️  مدیر ریسک {'فعال' if not config.get('ENABLE_RISK_MANAGER', True) else 'غیرفعال'} شد")
            ),
            'toggle_dry_run': lambda: (
                config.update_setting('ENABLE_DRY_RUN', not config.get('ENABLE_DRY_RUN', False)),
                print(f"\n🔧 حالت آزمایشی {'فعال' if not config.get('ENABLE_DRY_RUN', False) else 'غیرفعال'} شد")
            ),
            'skip': lambda: print("\n⏩ رد کردن زمان انتظار"),
            'help': print_help
        }
        
        handler = action_handlers.get(action)
        if handler:
            handler()
    
    def print_status(self):
        """نمایش وضعیت ربات"""
        stats = self.bot_state.get_statistics()
        
        print(f"\n📊 وضعیت ربات:")
        print(f"   زمان اجرا: {stats['runtime_seconds']//3600}:{stats['runtime_seconds']%3600//60:02d}")
        print(f"   تحلیل‌ها: {stats['analysis_count']}")
        print(f"   معاملات: {stats['trade_count']}")
        print(f"   موفق: {stats['successful_trades']}")
        print(f"   ناموفق: {stats['failed_trades']}")
        
        if stats['trade_count'] > 0:
            print(f"   نرخ موفقیت: {stats['success_rate']:.1f}%")
        
        print(f"   سود کل: ${stats['total_profit']:.2f}")
        print(f"   سود روزانه: ${stats['daily_pnl']:.2f}")
        print(f"   ضررهای متوالی: {stats['consecutive_losses']}")
        print(f"   پوزیشن‌های فعال: {stats['active_positions']}")
    
    def cleanup(self):
        """تمیزکاری قبل از خروج"""
        print("\n🧹 در حال ذخیره وضعیت...")
        
        try:
            if self.mt5_client:
                self.mt5_client.disconnect()
                print("✅ اتصال MT5 قطع شد")
        except Exception as e:
            print(f"⚠️ خطا در قطع اتصال MT5: {e}")
    
    def print_summary(self):
        """چاپ خلاصه نهایی"""
        print(f"\n{'📊' * 20}")
        print("خلاصه نهایی اجرا")
        print(f"{'📊' * 20}")
        
        stats = self.bot_state.get_statistics()
        hours = stats['runtime_seconds'] // 3600
        minutes = (stats['runtime_seconds'] % 3600) // 60
        
        print(f"⏱️  زمان اجرا: {hours}:{minutes:02d}")
        print(f"📈 تعداد تحلیل‌ها: {stats['analysis_count']}")
        print(f"💰 تعداد معاملات: {stats['trade_count']}")
        
        if stats['trade_count'] > 0:
            print(f"✅ معاملات موفق: {stats['successful_trades']}")
            print(f"❌ معاملات ناموفق: {stats['failed_trades']}")
            print(f"📊 نرخ موفقیت: {stats['success_rate']:.1f}%")
        
        print(f"💵 سود کل: ${stats['total_profit']:.2f}")
        print(f"📊 سود روزانه: ${stats['daily_pnl']:.2f}")
        print(f"📉 ضررهای متوالی: {stats['consecutive_losses']}")
        print(f"\n✅ ربات با موفقیت متوقف شد")

# ==================== تابع اصلی ====================
def main():
    """تابع اصلی اجرای برنامه"""
    
    # پاکسازی صفحه
    os.system('cls' if os.name == 'nt' else 'clear')
    
    # نمایش پیام شروع
    print("🚀 سیستم در حال آماده‌سازی است...")
    
    try:
        bot = NDSBot()
        bot.run()
        
    except Exception as e:
        error_msg = f"\n💥 خطای بحرانی: {str(e)}"
        print(error_msg)
        import traceback
        traceback.print_exc()
        print("\n🔧 لطفاً خطا را بررسی کنید")

if __name__ == "__main__":
    main()