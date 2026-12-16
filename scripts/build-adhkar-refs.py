#!/usr/bin/env python3
"""
build-adhkar-refs.py — يضيف «الدليل» (حاشية المؤلف: الآية أو الحديث وفضل الذكر وتخريجه) لكل ذكر
في public/data/adhkar.json، من نسخة «حصن المسلم» المنقولة عن الكتاب المطبوع مع حواشيه:
https://github.com/asellam/HisnElMuslim (hisn.json)

الربط بنص الذكر بعد إزالة التشكيل، داخل الباب المقابل نفسه، وعدد التكرار يرجّح عند تطابق النص.
ما كان تطابقه دون ٠٫٨٥ لا يُربط إلا بعد مراجعة يدوية (MANUAL_ACCEPT)، والأخطاء المعروفة تُصحَّح في OVERRIDES.
بعد إعادة بناء الأذكار بـ build-adhkar.js يُعاد تشغيل هذا السكربت.

الاستخدام: python3 scripts/build-adhkar-refs.py path/to/asellam/hisn.json
"""
import difflib, json, re, sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'public' / 'data' / 'adhkar.json'
DIAC = re.compile(r'[ؐ-ًؚ-ٰٟۖ-ۭـ]')

# روجعت يدويًا: النص عندنا أطول (صيغة المساء أو عدد المرات أو تتمة)، والحاشية هي حاشية الذكر نفسه
MANUAL_ACCEPT = {(27, 2), (27, 3), (27, 6), (27, 14), (27, 16), (27, 17), (27, 21), (27, 22), (28, 11),
                 (13, 0), (17, 0), (19, 0), (31, 0), (40, 0), (42, 0), (57, 0)}
TASBIH_SLEEP = 'من قال ذلك عندما يأوي إلى فراشه كان خيرًا له من خادم. البخاري مع الفتح 7/ 71 ومسلم 4/ 2091'
OVERRIDES = {
    (28, 7): TASBIH_SLEEP,  # التسبيح قبل النوم مقسّم في المصدر ثلاثة أذكار
    (72, 0): 'مسلم 3/ 1626',  # في المصدر «3/ 126» بسقوط رقم، والصواب كما في نسخة أخرى من الكتاب
    (86, 0): 'أخرجه التّرمذي رقم 2035 وانظر صحيح الجامع 6244 وصحيح التّرمذي 2/ 200',  # نص الذكر «جزاك الله خيرًا»
}
DROP = set()

# ===== تصحيحات المراجعة الشرعية =====
DISPUTED = 'وفي ثبوته خلاف بين أهل العلم: حسّنه بعضهم، وضعّفه الألباني.'
OVERRIDES.update({
    (27, 8): ('الآية 129 من سورة التوبة. وورد في فضل قولها سبعًا صباحًا ومساءً أثرٌ عند أبي داود 4/ 321 '
              'موقوفًا على أبي الدرداء رضي الله عنه، مختلفٌ في ثبوته: صحّح إسناده الأرناؤوط، وضعّفه الألباني.'),
    (27, 23): ('في فضل الصلاة على النبي ﷺ عمومًا: «من صلى عليّ واحدةً صلى الله عليه عشرًا» مسلم 1/ 288. '
               'أما تخصيص عشرٍ صباحًا وعشرٍ مساءً فحديثه عند الطبراني منقطع الإسناد، وضعّفه الألباني.'),
    (88, 0): 'مسلم 1/ 555، وفي رواية: من آخر الكهف 1/ 556. والاستعاذة من فتنته بعد التشهد: البخاري 2/ 102 ومسلم 1/ 412.',
    (19, 1): 'البخاري 1/ 199 ومسلم 1/ 350',
    (19, 2): 'مسلم 1/ 353 وأبو داود 1/ 230',
    (14, 0): 'مسلم 1/ 494، وزيادة (اللهم اعصمني من الشيطان الرجيم) لابن ماجه، انظر صحيح ابن ماجه 1/ 129',
    (25, 5): ('من قرأها دبر كل صلاة لم يمنعه من دخول الجنة إلا أن يموت. النسائي في عمل اليوم والليلة برقم 100، '
              'وابن السني برقم 121، وصححه الألباني في صحيح الجامع 5/ 339 والسلسلة الصحيحة 2/ 697 برقم 972'),
})
# استبدالات داخل دليل ذكر بعينه (أخطاء أرقام في الكتاب أو النسخ)
ITEM_SUBS = {
    (27, 6): [('أدي', 'أدى'), ('يمسى', 'يمسي')],
    (27, 12): [('أبو داود 4/ 418', 'أبو داود 4/ 318')],
    (27, 14): [('زاد المعاد 2/ 273', 'زاد المعاد 2/ 373')],
    (22, 0): [('البخاري مع الفتح 1/ 13', 'البخاري مع الفتح 2/ 311')],
    (101, 0): [('صحيح التّرمذي 2/ 155', 'صحيح التّرمذي 3/ 155')],
    (130, 1): [('البخاري 7/ 67', 'البخاري 7/ 167')],
    (11, 0): [('فذكر بيته فذكر الله', 'فذكر الله')],
    (5, 0): [('برقم 49 صحيح الجامع', 'برقم 49 وصحيح الجامع')],
    (56, 1): [("'الحديث'", 'هذا الدعاء')],
}
# تنبيه على درجة ما اختُلف في ثبوته، وتمييز ما ليس حديثًا مرفوعًا
APPEND = {(27, 5): DISPUTED, (27, 6): DISPUTED, (27, 14): DISPUTED, (11, 0): DISPUTED, (68, 1): DISPUTED,
          (27, 12): 'ولفظ «كان حقًا على الله أن يرضيه» ضعّفه الألباني، وأصل الذكر ثابت في صحيح مسلم.'}
PREPEND = {(47, 0): 'أثرٌ عن الحسن البصري رحمه الله، وليس حديثًا مرفوعًا.',
           (56, 0): 'من كلام أهل العلم في الدعاء للطفل في صلاة الجنازة، وليس حديثًا مرفوعًا.',
           (93, 0): 'من فعل عائشة رضي الله عنها، وليس حديثًا مرفوعًا.'}

# إحالات إلى صفحات الكتاب المطبوع، وأخطاء نسخ
FIXES = [
    (r'\s*وانظر فضلها في ص 146، حديث رقم 255', ''),
    (r'انظر تخريج روايات الحديث السابق رقم 20', 'انظر تخريج دعاء دخول المسجد'),
    (r'ص 3[13] من هذا الكتاب', 'في أذكار الصباح والمساء'),
    (r'وأبو موقوف', 'وأبو داود موقوفًا'),
    (r'الحيدث', 'الحديث'),
    (r'صحيح أبو داود', 'صحيح أبي داود'),
    (r'أنظر', 'انظر'),
    (r'\s*"([^"]+)"\s*', r' «\1» '),   # علامات التنصيص العربية بدل " التي تنقلب في النص العربي
    (r' +([،.:؛])', r'\1'),
    (r'(انظر|وقال):(?=\S)', r'\1: '),
    (r' {2,}', ' '),
]


def norm(s):
    s = DIAC.sub('', s)
    s = re.sub('[أإآٱ]', 'ا', s).replace('ى', 'ي').replace('ة', 'ه').replace('ؤ', 'و').replace('ئ', 'ي')
    s = re.sub(r'[^ء-ي ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def clean(ref):
    ref = ref.replace('\r\n', '\n').replace('\r', '\n')
    ref = re.sub(r'[ \t]+', ' ', ref)
    ref = re.sub(r'\n\s*\n+', '\n', ref).strip()
    # «عَشرَ مَرَّاتٍ:» في أول الحاشية (بأي تشكيل) تُضم إلى سطرها
    first, _, rest = ref.partition('\n')
    if DIAC.sub('', first).strip() == 'عشر مرات:':
        ref = 'عشر مرات: ' + rest.strip()
    for a, b in FIXES:
        ref = re.sub(a, b, ref)
    return ref.strip()


def main():
    src = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    data = json.loads(OUT.read_text(encoding='utf-8'))
    ratio = lambda a, b: difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
    chapters = {norm(k): v['Adhkar'] for k, v in src.items()}
    linked, skipped = 0, []
    for ch in data['chapters']:
        title = norm(ch['title'])
        keys = ['اذكار الصباح', 'اذكار المساء'] if ch['id'] == 27 else [max(chapters, key=lambda k: ratio(title, k))]
        pool = [a for k in keys for a in chapters[k]]
        for i, it in enumerate(ch['items']):
            it.pop('ref', None)
            key = (ch['id'], i)
            if key in DROP:
                skipped.append(key); continue
            if key in OVERRIDES:
                it['ref'] = OVERRIDES[key]; linked += 1; continue
            t = norm(it['text'])
            best = max(pool, key=lambda a: ratio(t, norm(a['Text'])) + (0.05 if int(a.get('Count') or 1) == it['repeat'] else 0))
            r = ratio(t, norm(best['Text']))
            ref = clean(best.get('Reference', ''))
            if ref and (r >= 0.85 or key in MANUAL_ACCEPT):
                for a, b in ITEM_SUBS.get(key, []):
                    assert a in ref, (key, a)
                    ref = ref.replace(a, b)
                if key in APPEND: ref = ref.rstrip('.') + '. ' + APPEND[key]
                if key in PREPEND: ref = PREPEND[key] + '\n' + ref
                it['ref'] = ref; linked += 1
            else:
                skipped.append(key)
    data['refSource'] = 'حواشي «حصن المسلم» للقحطاني (تخريج المؤلف)'
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    total = sum(len(c['items']) for c in data['chapters'])
    print(f'✓ الدليل لـ {linked} من {total} ذكر؛ بلا دليل: {skipped}')


if __name__ == '__main__':
    main()
