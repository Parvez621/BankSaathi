export const DEPOSIT = 'deposit-slip-demo';
export const PASSBOOK = 'passbook-update-demo';
export const DEBIT = 'debit-card-demo';
export const SERVICES = [DEPOSIT, PASSBOOK, DEBIT];
export const FIELDS = ['account_holder', 'account_number', 'amount'];

const SECRET = /\b(?:o[ .-]*t[ .-]*p|p[ .-]*i[ .-]*n|c[ .-]*v[ .-]*v|pass[ -]*word|pass[ -]*code|one[ -]*time[ -]*(?:code|password)|security[ -]*code|verification[ -]*code)\b|ओ\s*टी\s*पी|पिन|पासवर्ड|सी\s*वी\s*वी|सुरक्षा कोड/iu;

export function inputError(value, max = 500) {
  const text = value.normalize('NFKC').trim();
  if (!text) return 'invalid';
  if (text.length > max) return 'tooLarge';
  if (SECRET.test(text)) return 'secrets';
  return null;
}

export function conversationValue(value, session) {
  if (session?.current_step === 'account_number' ||
      /account (?:no\.?|number)|khata (?:no\.?|number)|खाता (?:नंबर|संख्या|नम्बर)/iu.test(value)) {
    return '••••';
  }
  return value.replace(/\p{Nd}(?:[\s-]*\p{Nd}){7,}/gu, '••••');
}

const hindiNumbers = 'शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्नासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे'.split(' ');
const englishOnes = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
const englishTens = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];

function numberWords(number, language) {
  const hi = language === 'hi';
  if (number < 100) {
    if (hi) return hindiNumbers[number];
    if (number < 20) return englishOnes[number];
    const remainder = number % 10;
    return englishTens[Math.floor(number / 10)] + (remainder ? `-${englishOnes[remainder]}` : '');
  }
  const [base, unit] = number >= 100000 ? [100000, hi ? 'लाख' : 'lakh']
    : number >= 1000 ? [1000, hi ? 'हज़ार' : 'thousand'] : [100, hi ? 'सौ' : 'hundred'];
  const remainder = number % base;
  return `${numberWords(Math.floor(number / base), language)} ${unit}${remainder ? ` ${numberWords(remainder, language)}` : ''}`;
}

export function amountWords(amount, language) {
  if (!/^\d{1,7}\.\d{2}$/.test(amount)) return '—';
  const [rupees, paise] = amount.split('.').map(Number);
  const hi = language === 'hi';
  const whole = `${numberWords(rupees, language)} ${hi ? (rupees === 1 ? 'रुपया' : 'रुपये') : (rupees === 1 ? 'rupee' : 'rupees')}`;
  return paise
    ? `${whole} ${hi ? 'और' : 'and'} ${numberWords(paise, language)} ${hi ? (paise === 1 ? 'पैसा' : 'पैसे') : (paise === 1 ? 'paisa' : 'paise')}`
    : whole;
}

export function formatAmount(amount, language) {
  if (!/^\d{1,7}\.\d{2}$/.test(amount)) return '—';
  return new Intl.NumberFormat(language === 'hi' ? 'hi-IN' : 'en-IN', {
    style: 'currency', currency: 'INR', minimumFractionDigits: amount.endsWith('.00') ? 0 : 2,
  }).format(Number(amount));
}
