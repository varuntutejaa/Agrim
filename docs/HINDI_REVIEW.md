# Hindi text for a native speaker to check

Every Hindi line Agrim shows or sends, with its English original where there is one. The public map, the hotspot
card, the risk levels and advice, Agrim Sathi's frame, the masthead, the citizen SMS and the voice-call script are
in Hindi; officer tools stay in English. Placeholders like `${mm}` or `{name}` are filled in by the app (numbers,
place names, times); keep them as they are.

Please write a better wording in the last column wherever a line sounds machine-translated, too formal, or unclear
to someone reading it on a phone in a hurry. The lines in "Check these first" are the ones we already suspect.

Regenerate the full table after code changes with `python scripts/hindi_lines.py .` (it reads `web/src/i18n.ts`
and every tracked file under `web/src` and `api` with Hindi text).

## Check these first

| # | Where | Hindi now | English meaning | Why it's flagged |
|---|---|---|---|---|
| 1 | `api/engine_view.py:31-35`, `web/src/engine.ts:61-65` | गंभीर जोखिम / उच्च जोखिम / मध्यम जोखिम / कम जोखिम / जानकारी उपलब्ध नहीं | Severe / High / Moderate / Low risk / Information unavailable | The five levels, shown everywhere; उच्च is formal next to कम. They must stay identical in both files (a test checks this) |
| 2 | `api/alerts.py:90` (citizen SMS) | Agrim पायलट: {name} पर जलभराव का गंभीर जोखिम, {when}। … | Agrim pilot: Severe risk of waterlogging at {name}, {when}. … | Goes out by SMS. Place names stay in Latin script inside Hindi; should they be in Devanagari? |
| 3 | `api/alerts.py:105` (all-clear SMS) | Agrim पायलट: {name} पर जलभराव का खतरा टल गया है और जगह की जाँच हो चुकी है। सावधानी से चलें। | All clear at {name}. The risk has passed and the spot has been checked. Drive with care. | Goes out by SMS |
| 4 | `api/engine_view.py:122` (reason) | असामान्य बारिश: 2023-25 के मानसून के {p}% घंटों से ज़्यादा असामान्य (इंजन का एनॉमली मॉडल) | Unusual rain: more extreme than {p}% of monsoon hours in 2023-25 (the engine's anomaly model) | "एनॉमली मॉडल" is jargon on a public card |
| 5 | `api/engine_view.py:50` (no assessment) | इस जगह का अभी कोई आकलन नहीं है। इसका मतलब यह नहीं कि जगह सुरक्षित है: … | No assessment for this spot right now. That does not mean it is safe: … | Must never read as "safe" |
| 6 | `web/src/App.tsx:113` (simulator banner) | तूफ़ान का ऐतिहासिक रीप्ले: 23 अगस्त 2026 | Historical storm replay: 23 Aug 2026 | "रीप्ले" is borrowed English; is it clear that this is not a forecast? |
| 7 | `web/src/engine.ts:77` (replay windows) | 08:30 से 24 घंटे / उसके बाद 24 घंटे | 24 h from 08:30 / The 24 h after | Short button labels |
| 8 | `web/src/live/RiskCard.tsx:51` | जोखिम के स्तर बारिश और जगह की संवेदनशीलता से तुलनात्मक गंभीरता हैं, जलभराव की संभावना नहीं। | Risk levels are relative severity from rain and the spot's vulnerability, not probabilities of waterlogging | Must not read as a probability |
| 9 | `api/engine_view.py:40-48` (advice) | (see table) | What to do at each level | The advice citizens act on; long sentences |

## Every Hindi line

| Where | Key | English | Hindi | Better wording (reviewer) |
|---|---|---|---|---|
| web/src/i18n.ts:39 | subtitle | Gurugram waterlogging risk | गुरुग्राम जलभराव जोखिम | |
| web/src/i18n.ts:40 | pilot | A SustainX 2026 pilot. Not an official website of MCG or the Government of India. | SustainX 2026 का एक पायलट। यह MCG या भारत सरकार की आधिकारिक वेबसाइट नहीं है। | |
| web/src/i18n.ts:41 | pilotShort | Pilot. Not an official MCG or Government website. | पायलट। MCG या सरकार की आधिकारिक वेबसाइट नहीं। | |
| web/src/i18n.ts:42 | skip | Skip to main content | मुख्य सामग्री पर जाएँ | |
| web/src/i18n.ts:43 | textSize | Text size | अक्षर का आकार | |
| web/src/i18n.ts:44 | textSmaller | Smaller text | छोटे अक्षर | |
| web/src/i18n.ts:45 | textNormal | Normal text | सामान्य अक्षर | |
| web/src/i18n.ts:46 | textLarger | Larger text | बड़े अक्षर | |
| web/src/i18n.ts:47 | homeLabel | Agrim home | Agrim होम | |
| web/src/i18n.ts:48 | flag | Flag of India | भारत का राष्ट्रीय ध्वज | |
| web/src/i18n.ts:49 | tabs | Home / Map / Simulator / MCG desk / Field check / About / MCG staff login / Community | होम / नक्शा / सिम्युलेटर / MCG डेस्क / फ़ील्ड जाँच / परिचय / MCG स्टाफ़ लॉगिन / समुदाय | |
| web/src/i18n.ts:50 | staff | MCG staff login / Sign out / MCG staff / Signed in as / Off / On / Simulator off: the site shows today. Click for a historical storm replay of 23 Aug 2026, on the rain recorded then. / Simulator on: a historical storm replay of 23 Aug 2026, on the rain recorded then (not a forecast available at the time). Click to go back to today. / Simulator | MCG स्टाफ़ लॉगिन / साइन आउट / MCG स्टाफ़ / साइन इन: / बंद / चालू / सिम्युलेटर बंद: साइट आज का दिन दिखा रही है। 23 अगस्त 2026 के तूफ़ान का ऐतिहासिक रीप्ले (उस समय दर्ज बारिश पर) देखने के लिए क्लिक करें। / सिम्युलेटर चालू: 23 अगस्त 2026 के तूफ़ान का ऐतिहासिक रीप्ले, उस समय दर्ज बारिश पर (उस समय उपलब्ध पूर्वानुमान नहीं)। आज पर लौटने के लिए क्लिक करें। / सिम्युलेटर | |
| web/src/i18n.ts:51 | nav | About pages / Live / Risk unavailable | परिचय के पन्ने / लाइव / जोखिम उपलब्ध नहीं | |
| web/src/i18n.ts:52 | waking | Connecting to the live server. The free server can take up to a minute to wake. | लाइव सर्वर से जुड़ रहे हैं। मुफ़्त सर्वर को चालू होने में एक मिनट तक लग सकता है। | |
| web/src/i18n.ts:53 | down | Can't reach the live server right now. | अभी लाइव सर्वर से संपर्क नहीं हो पा रहा। | |
| web/src/i18n.ts:54 | retry | Try again | फिर कोशिश करें | |
| web/src/i18n.ts:55 | ago | ${Math.max(1, Math.round(hours * 60))} minutes ago / ${Math.round(hours)} hour${Math.round(hours) === 1 ? "" : "s"} ago / ${Math.round(hours / 24)} days ago | ${Math.max(1, Math.round(hours * 60))} मिनट पहले / ${Math.round(hours)} घंटे पहले / ${Math.round(hours / 24)} दिन पहले | |
| api/alerts.py:9 |  |  | MCG; exercise messages (the simulator's replay) are marked EXERCISE / अभ्यास. Risk levels are relative | |
| api/alerts.py:27 |  |  | भारी बारिश के दौरान और बाद में इससे बचें; जिस पानी की गहराई न दिखे उसमें गाड़ी न चलाएँ। | |
| api/alerts.py:29 |  |  | हो सके तो उस समय इससे बचें, या ज़्यादा समय लेकर चलें। | |
| api/alerts.py:30 |  |  | सुबह / दोपहर / शाम / रात | |
| api/alerts.py:38 |  |  | रात | |
| api/alerts.py:49 |  |  | आज / कल | |
| api/alerts.py:55 |  |  | इन 24 घंटों में | |
| api/alerts.py:60 |  |  | {ph} {_part_hi(pk)} {pk.strftime('%-I')} बजे के आसपास | |
| api/alerts.py:63 |  |  | {oh} {_part_hi(on)} {on.strftime('%-I')} बजे से, सबसे ज़्यादा {ph} {_part_hi(pk)} {pk.strftime('%-I')} बजे | |
| api/alerts.py:87 |  |  | अभ्यास:  | |
| api/alerts.py:90 |  |  | {tag_hi}Agrim पायलट: {item['name']} पर जलभराव का {item['label_hi']}, {item['when_hi']}। {tip_hi} | |
| api/alerts.py:104 |  |  | अभ्यास:  | |
| api/alerts.py:105 |  |  | {tag_hi}Agrim पायलट: {name} पर जलभराव का खतरा टल गया है और जगह की जाँच हो चुकी है। सावधानी से चलें। | |
| api/engine_view.py:31 |  |  | कम जोखिम | |
| api/engine_view.py:32 |  |  | मध्यम जोखिम | |
| api/engine_view.py:33 |  |  | उच्च जोखिम | |
| api/engine_view.py:34 |  |  | गंभीर जोखिम | |
| api/engine_view.py:35 |  |  | जानकारी उपलब्ध नहीं | |
| api/engine_view.py:40 |  |  | इस समय की बारिश से जोखिम कम है। सामान्य रूप से यात्रा करें, पर अचानक तेज़ बारिश में सावधानी रखें। | |
| api/engine_view.py:42 |  |  | तेज़ बारिश में सड़क पर पानी भर सकता है। ज़्यादा समय लेकर चलें और भरे पानी में गाड़ी न चलाएँ। | |
| api/engine_view.py:44 |  |  | सबसे ज़्यादा जोखिम के समय जलभराव का ख़तरा ज़्यादा है। हो सके तो उस समय यह जगह टालें या दूसरा रास्ता लें। | |
| api/engine_view.py:47 |  |  | गंभीर जलभराव का ख़तरा। तेज़ बारिश के दौरान और बाद में यह जगह टालें; जिस पानी की गहराई न दिखे,  | |
| api/engine_view.py:48 |  |  | उसमें न गाड़ी चलाएँ, न पैदल जाएँ। | |
| api/engine_view.py:50 |  |  | इस जगह का अभी कोई आकलन नहीं है। इसका मतलब यह नहीं कि जगह सुरक्षित है: जाने से पहले हालात देख लें। | |
| api/engine_view.py:55 |  |  | निचला इलाका | |
| api/engine_view.py:56 |  |  | गाद से भरी नालियाँ | |
| api/engine_view.py:57 |  |  | नाली में रुकावट | |
| api/engine_view.py:58 |  |  | बरसाती नाली नहीं | |
| api/engine_view.py:59 |  |  | GMDA का मुख्य नाला उफनता है | |
| api/engine_view.py:60 |  |  | ऊँचाई से बहकर आता पानी | |
| api/engine_view.py:65 |  |  | निचला पुराना शहर, घनी बसावट, दर्ज नाली समस्याएँ | |
| api/engine_view.py:67 |  |  | मध्यम ऊँचाई, मिली-जुली ज़मीन, कम दर्ज नाली समस्याएँ | |
| api/engine_view.py:69 |  |  | दक्षिण और पूर्व की ऊँची ज़मीन, खुला या शहर-किनारे का इलाका | |
| api/engine_view.py:72 |  |  | MCG की सूची की सबसे कम संवेदनशील चौथाई जगहों में | |
| api/engine_view.py:73 |  |  | MCG की सूची में औसत से कम संवेदनशील | |
| api/engine_view.py:74 |  |  | MCG की सूची में औसत से ज़्यादा संवेदनशील | |
| api/engine_view.py:75 |  |  | MCG की सूची की सबसे संवेदनशील चौथाई जगहों में | |
| api/engine_view.py:76 |  |  | संवेदनशीलता अस्थायी: MCG ने कारण नहीं दिया | |
| api/engine_view.py:80 |  |  | इस जगह के MCG निर्देशांक सत्यापित नहीं हैं, इसलिए इंजन इसे मौसम ग्रिड पर नहीं रख सकता। | |
| api/engine_view.py:82 |  |  | MCG की सूची में इस जगह की लोकेशन नहीं है, इसलिए इंजन इसका आकलन नहीं कर सकता। | |
| api/engine_view.py:83 |  |  | इस समय के लिए उपयोगी मौसम डेटा नहीं, इसलिए आकलन नहीं। | |
| api/engine_view.py:84 |  |  | हाल का पूर्वानुमान नहीं मिल सका, इसलिए आकलन नहीं। | |
| api/engine_view.py:85 |  |  | यह बिंदु इंजन के किसी रिकॉर्ड से नहीं जुड़ा है। | |
| api/engine_view.py:108 |  |  | पूर्वानुमान / दर्ज | |
| api/engine_view.py:114 |  |  | तेज़ बौछारें: 3 घंटे में लगभग {r3:.0f} मिमी बारिश ({tag_hi}) | |
| api/engine_view.py:117 |  |  | दिन भर में भारी बारिश: 24 घंटे में लगभग {r24:.0f} मिमी ({tag_hi}) | |
| api/engine_view.py:122 |  |  | असामान्य बारिश: 2023-25 के मानसून के {p}% घंटों से ज़्यादा असामान्य (इंजन का एनॉमली मॉडल) | |
| api/engine_view.py:126 |  |  | ज़मीन पहले से गीली है, इसलिए पानी कम सोखा जाएगा | |
| api/engine_view.py:129 |  |  | इस समय यहाँ तेज़ बारिश कम या नहीं ({tag_hi}) | |
| api/engine_view.py:139 |  |  | जानी-पहचानी जलभराव जगह:  /  (MCG सूची) | |
| api/engine_view.py:142 |  |  | MCG की सूची की जलभराव जगह (कारण दर्ज नहीं) | |
| api/engine_view.py:146 |  |  | आसपास ज़्यादातर पक्की ज़मीन और इमारतें (250 मी में {built:.0f}%), इसलिए पानी जल्दी बहकर जमा होता है | |
| api/sathi.py:91 |  |  | सेक्टर / सोहना / पालम विहार / सुशांत लोक | |
| api/sathi.py:92 |  |  | राजेंद्र पार्क / सूरत नगर / वजीराबाद / वज़ीराबाद | |
| api/sathi.py:93 |  |  | बसई / साउथ सिटी / इस्लामपुर / चक्करपुर / सिविल लाइन | |
| api/sathi.py:94 |  |  | पटेल नगर / अशोक विहार / लक्ष्मण विहार / बादशाहपुर | |
| api/sathi.py:95 |  |  | भोंडसी / डूंडाहेड़ा / नाथूपुर / सिकंदरपुर / कादरपुर | |
| api/sathi.py:96 |  |  | उल्लावास / बहरामपुर / फाजिलपुर / धनकोट / धनवापुर | |
| api/sathi.py:97 |  |  | नाहरपुर / सिलोखेड़ा / कन्हई / भीम नगर / सुभाष नगर | |
| api/sathi.py:98 |  |  | मदनपुरी / खेड़ी / शीतला / रोज़वुड / रोजवुड / उप्पल | |
| api/sathi.py:99 |  |  | विपुल / वाटिका / मारुति कुंज / घाटा / अर्दी सिटी | |
| api/sathi.py:100 |  |  | सन सिटी / हंस एन्क्लेव / दुंडाहेड़ा / सरहौल | |
| api/sathi.py:107 |  |  | सेक्टर[\s.-]*(\d{1,3}) | |
| api/sathi.py:155 |  |  | (?:^\|\s)(\S.+?)\s+से\s+(.+?)\s+(?:तक\|जाना\|जा\s\|जाने\|जाऊं\|जाऊँ\|का\s+रास्ता) | |
| api/sathi.py:157 |  |  | \b(route\|way\|reach\|go(?:ing)? to\|drive to\|travel\|commute\|stops?)\b\|रास्ता\|जाना\|पहुँच\|से .* तक | |
| api/sathi.py:161 |  |  | ([ऀ-ॿ\w][ऀ-ॿ\w .-]{2,30}?)\s+(?:पर\|में\|के पास\|तक)(?:\s\|[?।.!,]\|$) | |
| api/sathi.py:173 |  |  | ^(?:मुझे\|मैं\|हमें\|हम\|क्या\|आज\|कल)\s+ | |
| api/sathi.py:180 |  |  | """Places the question names ("to Subhash Chowk", "near Hero Honda Chowk", "सोहना रोड पर"), by pattern.""" | |
| api/sathi.py:195 |  |  | day after tomorrow\|परसों / \btomorrow\b\|\bkal\b\|कल | |
| api/sathi.py:196 |  |  | \btoday\b\|\btonight\b\|\baaj\b\|आज | |
| api/sathi.py:197 |  |  | \bmorning\b\|सुबह / \bafternoon\b\|दोपहर | |
| api/sathi.py:198 |  |  | \bevening\b\|शाम / \btonight\b\|\bnight\b\|रात | |
| api/sathi.py:199 |  |  | \b(\d{1,2})(?::(\d{2}))?\s*(am\|pm\|बजे)\b\|\b(\d{1,2}):(\d{2})\b | |
| api/sathi.py:215 |  |  | बजे | |
| web/src/App.tsx:111 |  |  | सिम्युलेटर चालू | |
| web/src/App.tsx:113 |  |  | तूफ़ान का ऐतिहासिक रीप्ले: ${SIM_LABEL.hi} | |
| web/src/App.tsx:116 |  |  | MCG रिस्क इंजन, उस समय NASA सैटेलाइट में दर्ज बारिश पर चलाया गया (मौसम पैनल में IMD रेन गेज की बारिश)। यह बारिश पहले से किसी के पास नहीं थी, इसलिए यह पहले से किया गया पूर्वानुमान नहीं है, और आज का पूर्वानुमान भी नहीं। | |
| web/src/App.tsx:120 |  |  | आज पर लौटें | |
| web/src/api.ts:50 |  |  | डेटा नहीं | |
| web/src/api.ts:51 |  |  | बारिश नहीं | |
| web/src/api.ts:52 |  |  | बहुत हल्की बारिश | |
| web/src/api.ts:53 |  |  | हल्की बारिश | |
| web/src/api.ts:54 |  |  | मध्यम बारिश | |
| web/src/api.ts:55 |  |  | भारी बारिश | |
| web/src/api.ts:56 |  |  | बहुत भारी बारिश | |
| web/src/api.ts:57 |  |  | अत्यंत भारी बारिश | |
| web/src/community/CommunityPage.tsx:41 |  |  | समुदाय / अपने पास के जलभराव की रिपोर्ट करें और दूसरों की रिपोर्ट देखें। रिपोर्ट तुरंत दिखती है और बिना जाँची के रूप में चिह्नित होती है। | |
| web/src/community/CommunityPage.tsx:42 |  |  | जलभराव की रिपोर्ट करें / आपकी जानकारी / आपका नाम / फ़ोन (वैकल्पिक) / निजी रहेगा: सिर्फ़ MCG स्टाफ़ देखेगा, संपर्क के लिए। | |
| web/src/community/CommunityPage.tsx:43 |  |  | पोस्ट के साथ मेरा पहला नाम दिखाएँ (वरना \"निवासी\" लिखा होगा) / जगह की फ़ोटो / फ़ोटो ज़रूरी है: इससे पता चलता है क्या हो रहा है। | |
| web/src/community/CommunityPage.tsx:44 |  |  | फ़ोटो लें / फ़ोटो अपलोड करें / फ़ोटो हटाएँ / यह कहाँ है? / मेरी लाइव लोकेशन / आपको ढूँढ रहे हैं… | |
| web/src/community/CommunityPage.tsx:45 |  |  | लोकेशन की अनुमति नहीं मिली। खोजें या नक्शे पर चुनें। / जगह खोजें / नक्शे पर चुनें / फ़ोटो की लोकेशन लें | |
| web/src/community/CommunityPage.tsx:46 |  |  | लोकेशन / ±${Math.round(m)} मी. / क्या हो रहा है? | |
| web/src/community/CommunityPage.tsx:47 |  |  | जलभराव / नाला बंद / सड़क बंद / कुछ और | |
| web/src/community/CommunityPage.tsx:48 |  |  | कितना गहरा? / टखने तक / घुटने तक / कमर तक / गाड़ियाँ फँसीं | |
| web/src/community/CommunityPage.tsx:49 |  |  | नोट: क्या हो रहा है और सटीक जगह / जैसे: फ़्लाईओवर के नीचे बाईं लेन में घुटने तक पानी, पेट्रोल पंप के पास। गाड़ियाँ वापस मुड़ रही हैं। | |
| web/src/community/CommunityPage.tsx:50 |  |  | नोट में फ़ोन नंबर न लिखें। / मैं सहमत हूँ कि मेरी फ़ोटो, नोट और जगह सार्वजनिक रूप से दिखेंगे। | |
| web/src/community/CommunityPage.tsx:51 |  |  | रिपोर्ट पोस्ट करें / पोस्ट हो रही है… / धन्यवाद। आपकी रिपोर्ट नीचे दिख रही है। | |
| web/src/community/CommunityPage.tsx:52 |  |  | अपना नाम लिखें। / फ़ोटो जोड़ें। / लोकेशन चुनें। / छोटा नोट लिखें (कम से कम 5 अक्षर)। / सहमति पर टिक करें। | |
| web/src/community/CommunityPage.tsx:53 |  |  | ताज़ा रिपोर्ट / लोगों की बिना जाँची रिपोर्ट, नई सबसे ऊपर। MCG ने जाँची नहीं हैं। / अभी कोई रिपोर्ट नहीं। पहली रिपोर्ट आपकी हो सकती है। | |
| web/src/community/CommunityPage.tsx:54 |  |  | नक्शे पर देखें / छिपाएँ / फिर दिखाएँ / MCG स्टाफ़ ने छिपाया / स्टाफ़ दृश्य: संपर्क जानकारी सिर्फ़ आपको दिखती है। | |
| web/src/community/CommunityPage.tsx:55 |  |  | फ़ोटो बिना छिपी लोकेशन जानकारी के पोस्ट होती हैं। चेहरे या नंबर प्लेट की नज़दीकी फ़ोटो न लें। | |
| web/src/community/CommunityPage.tsx:56 |  |  | ${d} या उससे पहले की कोई रिपोर्ट नहीं (सिम्युलेटर चालू)। | |
| web/src/community/CommunityPage.tsx:57 |  |  | सिम्युलेटर चालू है (${d})। असली रिपोर्ट आज की तारीख़ से पोस्ट होती है, इसलिए पहले सिम्युलेटर बंद करें। | |
| web/src/community/CommunityPage.tsx:58 |  |  | आज पर लौटें | |
| web/src/components/LandingPage.tsx:270 |  |  | Which roads to avoid, or what is on your route, in English or हिन्दी. Answers from the risk engine and Agrim's data. | |
| web/src/components/Masthead.tsx:137 |  |  | हिन्दी | |
| web/src/components/PlaceSearch.tsx:11 |  |  | गुरुग्राम में जगह खोजें / जगह, सड़क, गाँव या सेक्टर खोजें… | |
| web/src/components/PlaceSearch.tsx:12 |  |  | OpenStreetMap में नहीं मिली। पास की सड़क, गाँव या सेक्टर खोजें, या नक्शे पर उस जगह क्लिक करें। / खोज जवाब नहीं दे रही। फिर कोशिश करें। | |
| web/src/components/SathiChat.tsx:27 |  |  | अग्रिम साथी / अग्रिम साथी खोलें, जलभराव सहायक / बंद करें / अग्रिम साथी | |
| web/src/components/SathiChat.tsx:28 |  |  | जलभराव और किन सड़कों से बचें, पूछें | |
| web/src/components/SathiChat.tsx:29 |  |  | नमस्ते! मैं अग्रिम साथी हूँ। पूछिए किन सड़कों से बचना है, या किसी जगह और समय के बारे में (\"सुभाष चौक कल शाम\")। मैं MCG रिस्क इंजन के जोखिम स्तरों और MCG की जलभराव सूची से जवाब देता हूँ। | |
| web/src/components/SathiChat.tsx:30 |  |  | आज किन सड़कों से बचूँ? / राजीव चौक से सोहना रोड तक जाना है, कोई दिक्कत? / क्या सेक्टर 15 जलभराव वाली जगह है? / क्या अभी गुरुग्राम में बारिश हो रही है? | |
| web/src/components/SathiChat.tsx:31 |  |  | अपना सवाल लिखें… / भेजें / साथी लिख रहा है… / नई बातचीत | |
| web/src/components/SathiChat.tsx:32 |  |  | जवाब AI से, MCG रिस्क इंजन के जोखिम स्तरों और MCG की सूची के आधार पर; गलत भी हो सकते हैं। यह MCG की आधिकारिक सेवा नहीं है। आपातकाल: 112। | |
| web/src/components/SathiChat.tsx:33 |  |  | जवाब लिखने के लिए आपका सवाल एक AI सेवा (Groq) को भेजा जाता है। नाम या फ़ोन नंबर न लिखें। | |
| web/src/components/SathiChat.tsx:34 |  |  | अग्रिम साथी अभी चालू नहीं है: सर्वर को AI कुंजी चाहिए। | |
| web/src/components/SathiChat.tsx:35 |  |  | जवाब नहीं मिला। फिर से कोशिश करें। / रिस्क इंजन, इस पूर्वानुमान पर: / तूफ़ान का ऐतिहासिक रीप्ले: / नक्शे पर रास्ते देखें | |
| web/src/components/StaffLogin.tsx:24 |  |  | MCG स्टाफ़ साइन-इन | |
| web/src/components/StaffLogin.tsx:25 |  |  | MCG अधिकारियों और फ़ील्ड क्रू के लिए। सार्वजनिक साइट (होम, नक्शा, परिचय) के लिए साइन-इन नहीं चाहिए। | |
| web/src/components/StaffLogin.tsx:26 |  |  | यूज़रनेम / पासवर्ड / दिखाएँ / छिपाएँ / साइन इन करें / साइन इन हो रहा है… | |
| web/src/components/StaffLogin.tsx:27 |  |  | यूज़रनेम और पासवर्ड MCG देता है। खुद खाता नहीं बनाया जा सकता। | |
| web/src/components/StaffLogin.tsx:28 |  |  | पासवर्ड भूल गए या खाता रुक गया? MCG से रीसेट करवाएँ। | |
| web/src/components/StaffLogin.tsx:29 |  |  | साझा कंप्यूटर पर काम के बाद साइन आउट ज़रूर करें। | |
| web/src/components/StaffLogin.tsx:30 |  |  | हर भूमिका क्या कर सकती है | |
| web/src/components/StaffLogin.tsx:32 |  |  | MCG डेस्क: SOP चेकलिस्ट और अलर्ट; फ़ील्ड रिपोर्ट मंज़ूर करना। | |
| web/src/components/StaffLogin.tsx:33 |  |  | मौके से फ़ील्ड रिपोर्ट भेजना। | |
| web/src/components/StaffLogin.tsx:34 |  |  | डेस्क और फ़ील्ड रिपोर्ट देखना, अभ्यास चलाना। कोई लाइव काम नहीं। | |
| web/src/components/StaffLogin.tsx:35 |  |  | अधिकारी जितना सब कुछ। | |
| web/src/components/ui.tsx:97 |  |  | EXERCISE / अभ्यास | |
| web/src/engine.ts:61 |  |  | कम जोखिम | |
| web/src/engine.ts:62 |  |  | मध्यम जोखिम | |
| web/src/engine.ts:63 |  |  | उच्च जोखिम | |
| web/src/engine.ts:64 |  |  | गंभीर जोखिम | |
| web/src/engine.ts:65 |  |  | जानकारी उपलब्ध नहीं | |
| web/src/engine.ts:69 |  |  | कम / मध्यम / उच्च | |
| web/src/engine.ts:70 |  |  | गंभीर / उपलब्ध नहीं | |
| web/src/engine.ts:76 |  |  | अगले 24 घंटे / 24–48 घंटे | |
| web/src/engine.ts:77 |  |  | 08:30 से 24 घंटे / उसके बाद 24 घंटे | |
| web/src/engine.ts:91 |  |  | मिमी | |
| web/src/engine.ts:94 |  |  | ${amount} (दर्ज, 24 घंटे में) | |
| web/src/engine.ts:95 |  |  | ${amount} (24 घंटे में, मौसम मॉडलों का पूर्वानुमान) | |
| web/src/engine.ts:141 |  |  | आख़िरी पूर्वानुमान बहुत पुराना है, इसलिए अभी जोखिम का आकलन नहीं है। | |
| web/src/field/FieldReportPage.tsx:453 |  |  | DEMO / अभ्यास | |
| web/src/field/strings.ts:60 |  |  | जलभराव फ़ील्ड रिपोर्ट | |
| web/src/field/strings.ts:61 |  |  | हर जगह के लिए दो मिनट। “पानी नहीं” वाला जवाब भी उतना ही ज़रूरी है जितना “हाँ”। | |
| web/src/field/strings.ts:62 |  |  | गुरुग्राम में बारिश हो रही है। अपनी जगहों की फ़ील्ड जाँच भेजें। | |
| web/src/field/strings.ts:63 |  |  | गुरुग्राम में बारिश हो रही है | |
| web/src/field/strings.ts:64 |  |  | फ़ील्ड जाँच खोलें | |
| web/src/field/strings.ts:65 |  |  | पहले गंभीर और उच्च जोखिम वाली जगहें: | |
| web/src/field/strings.ts:66 |  |  | आपकी टीम | |
| web/src/field/strings.ts:67 |  |  | क्रू आईडी / अपना नाम या फ़ोन नंबर नहीं। जैसे Z3-JE-07। | |
| web/src/field/strings.ts:68 |  |  | ज़ोन / आपका MCG साइन-इन। रिपोर्ट में यही आईडी जाती है, नाम या फ़ोन नंबर कभी नहीं। | |
| web/src/field/strings.ts:69 |  |  | आपकी भूमिका सिर्फ़ डेमो रिपोर्ट भेज सकती है; असली रिपोर्ट के लिए क्रू या अधिकारी खाता चाहिए। | |
| web/src/field/strings.ts:70 |  |  | अभ्यास रिपोर्ट (डेमो): ट्रेनिंग में कभी इस्तेमाल नहीं होगी | |
| web/src/field/strings.ts:71 |  |  | जाँच क्यों? / बारिश की चेतावनी / रोज़ की जाँच / अन्य | |
| web/src/field/strings.ts:72 |  |  | आपके लिए भरा गया / अपने-आप / बदलें | |
| web/src/field/strings.ts:73 |  |  | समय / आपकी जगह (GPS) / मेरी जगह लें / आपकी जगह ढूँढ रहे हैं… | |
| web/src/field/strings.ts:74 |  |  | लोकेशन बंद है। इसे चालू करें, या सूची से जगह चुनें। | |
| web/src/field/strings.ts:75 |  |  | ±${Math.round(m)} मी. | |
| web/src/field/strings.ts:76 |  |  | सबसे नज़दीकी जानी-पहचानी जगह / ${Math.round(m)} मी. दूर | |
| web/src/field/strings.ts:77 |  |  | यहाँ बारिश (मॉडल का अनुमान) | |
| web/src/field/strings.ts:78 |  |  | पिछला 1 घंटा: ${a ?? "–"} मिमी · पिछले 3 घंटे: ${b ?? "–"} मिमी | |
| web/src/field/strings.ts:79 |  |  | रिस्क इंजन, अगले 24 घंटे (सबसे पास की MCG जगह) / 300 मी के अंदर कोई MCG जगह नहीं | |
| web/src/field/strings.ts:80 |  |  | गंभीर जोखिम / ज़्यादा जोखिम / मध्यम जोखिम / कम जोखिम / जानकारी उपलब्ध नहीं | |
| web/src/field/strings.ts:81 |  |  | लाल (पुराने नियम) / पीला (पुराने नियम) / हरा (पुराने नियम) | |
| web/src/field/strings.ts:82 |  |  | 1. जगह / यही जगह / दूसरी चुनें / नई जगह | |
| web/src/field/strings.ts:83 |  |  | जगह चुनें / जगह का नाम / पिन लगाने के लिए नक्शे पर टैप करें | |
| web/src/field/strings.ts:84 |  |  | पिन लग गया / नई जगहें पहले डेस्क पर जाँच के लिए जाती हैं। | |
| web/src/field/strings.ts:85 |  |  | सैटेलाइट नक्शे पर सटीक जगह पर पिन लगाएँ / जहाँ पानी है वहाँ टैप करें। ठीक करने के लिए पिन खिसकाएँ। | |
| web/src/field/strings.ts:86 |  |  | पिन / पिन हटाएँ / सैटेलाइट नक्शे पर पिन लगाएँ / हो गया | |
| web/src/field/strings.ts:87 |  |  | सैटेलाइट / सड़क / मेरी जगह पर जाएँ | |
| web/src/field/strings.ts:88 |  |  | आपके फ़ोन से ${Math.round(m)} मी. | |
| web/src/field/strings.ts:89 |  |  | 5. फ़ोटो / फ़ोटो लें / अपलोड करें / पानी होने पर ज़रूरी / ज़रूरी नहीं | |
| web/src/field/strings.ts:90 |  |  | यह फ़ोटो 2 घंटे से ज़्यादा पहले ली गई थी। / हटाएँ | |
| web/src/field/strings.ts:91 |  |  | फ़ोटो बिना छिपे लोकेशन डेटा के सेव होती हैं। चेहरे और नंबर प्लेट अभी धुंधले नहीं किए जाते: लोगों और प्लेटों की नज़दीकी फ़ोटो न लें। | |
| web/src/field/strings.ts:92 |  |  | 2. अभी सड़क पर पानी है? / हाँ / नहीं / “नहीं” वाला जवाब भी “हाँ” जितना ही ज़रूरी है। | |
| web/src/field/strings.ts:93 |  |  | 3. कितना गहरा? / टखने तक / घुटने तक / कमर तक / गाड़ियाँ फँसी | |
| web/src/field/strings.ts:94 |  |  | 4. कब से भरा है? | |
| web/src/field/strings.ts:95 |  |  | 1 घंटे से कम / 1 से 3 घंटे / 3 घंटे से ज़्यादा / पता नहीं | |
| web/src/field/strings.ts:96 |  |  | 6. नाले या गली-नालियाँ बंद हैं? / दिख नहीं रहा | |
| web/src/field/strings.ts:97 |  |  | 7. क्या कारें निकल पा रही हैं? / धीरे-धीरे | |
| web/src/field/strings.ts:98 |  |  | 8. टिप्पणी (वैकल्पिक) / डेस्क को कुछ बताना हो तो लिखें। नाम या फ़ोन नंबर नहीं। | |
| web/src/field/strings.ts:99 |  |  | आप ${spot} से ${Math.round(m)} मी. दूर हैं। कारण बताएँ, या नज़दीकी जगह चुनें। | |
| web/src/field/strings.ts:100 |  |  | कारण | |
| web/src/field/strings.ts:101 |  |  | रिपोर्ट भेजें / भेज रहे हैं… / भेज दी गई। धन्यवाद। | |
| web/src/field/strings.ts:102 |  |  | सिग्नल नहीं: रिपोर्ट इस फ़ोन में सेव है। ऑनलाइन होते ही भेज दी जाएगी। | |
| web/src/field/strings.ts:103 |  |  | ${n} रिपोर्ट भेजनी बाकी / अभी भेजें | |
| web/src/field/strings.ts:104 |  |  | ${n} रिपोर्ट नहीं भेजी जा सकीं: जाँचें और फिर भेजें | |
| web/src/field/strings.ts:105 |  |  | दूसरी जगह की रिपोर्ट | |
| web/src/field/strings.ts:107 |  |  | पहले अपनी क्रू आईडी लिखें। / जवाब दें: अभी सड़क पर पानी है? / गहराई चुनें। | |
| web/src/field/strings.ts:108 |  |  | समय चुनें। / फ़ोटो जोड़ें (पानी है)। / जगह चुनें, या नई जगह का नाम लिखें। | |
| web/src/field/strings.ts:109 |  |  | नई जगह के लिए पिन लगाएँ या GPS लें। / कारण लिखें: आप जगह से दूर हैं। | |
| web/src/field/strings.ts:110 |  |  | जवाब दें: नाले बंद हैं? / जवाब दें: कारें निकल पा रही हैं? | |
| web/src/live/LiveMap.tsx:57 |  |  | लाइव नक्शा / MCG की जलभराव जगहों पर जोखिम, MCG रिस्क इंजन से, लोगों की रिपोर्ट और लाइव मौसम के साथ। किसी भी जगह क्लिक करें। | |
| web/src/live/LiveMap.tsx:58 |  |  | तूफ़ान का ऐतिहासिक रीप्ले / ${d}: उस समय दर्ज सैटेलाइट बारिश पर रिस्क इंजन। यह पिछले तूफ़ान का रीप्ले है, पहले से किया गया पूर्वानुमान नहीं। | |
| web/src/live/LiveMap.tsx:59 |  |  | पूर्वानुमान ${t} IST पर जारी। प्रायोगिक: अभी पर्याप्त असली जलभराव से जाँचा नहीं गया। | |
| web/src/live/LiveMap.tsx:60 |  |  | रिस्क इंजन के नतीजे लोड हो रहे हैं… / रिस्क इंजन के नतीजे लोड नहीं हुए: हर जगह स्लेटी है (जानकारी उपलब्ध नहीं), इसका मतलब सुरक्षित नहीं। | |
| web/src/live/LiveMap.tsx:61 |  |  | अभी कोई उपयोगी पूर्वानुमान नहीं: हर जगह स्लेटी है (जानकारी उपलब्ध नहीं), इसका मतलब सुरक्षित नहीं। | |
| web/src/live/LiveMap.tsx:62 |  |  | MCG जलभराव जगहें / ${n} में से ${a} जगहों का आकलन हो सकता है; स्लेटी = आकलन नहीं (जगह जाँची नहीं गई या डेटा नहीं)। | |
| web/src/live/LiveMap.tsx:63 |  |  | सफ़ेद घेरा = अनुमानित जगह / स्तर तुलनात्मक गंभीरता हैं, जलभराव की संभावना नहीं। | |
| web/src/live/LiveMap.tsx:64 |  |  | लोगों की रिपोर्ट, पिछले 48 घंटे (बिना जाँची) / मेरी लाइव लोकेशन दिखाएँ | |
| web/src/live/LiveMap.tsx:65 |  |  | आपकी लाइव लोकेशन चालू है / इस ब्राउज़र में लोकेशन की अनुमति नहीं मिली। | |
| web/src/live/LiveMap.tsx:66 |  |  | यात्रा जाँचें / कहाँ से / कहाँ तक / मेरी लोकेशन / रास्ते दिखाएँ / जाँच हो रही है… | |
| web/src/live/LiveMap.tsx:67 |  |  | रास्ते हटाएँ / सुझाया गया / मिनट / किमी | |
| web/src/live/LiveMap.tsx:68 |  |  | रास्ते में / रास्ते में मध्यम या ज़्यादा जोखिम वाली कोई MCG जगह नहीं | |
| web/src/live/LiveMap.tsx:69 |  |  | अभी इस यात्रा के जोखिम की जानकारी नहीं (रिस्क इंजन के नतीजे उपलब्ध नहीं)। इसका मतलब यह नहीं कि रास्ता साफ़ है। | |
| web/src/live/LiveMap.tsx:70 |  |  | ${n} सूचीबद्ध जगह बिना आकलन | |
| web/src/live/LiveMap.tsx:71 |  |  | पास में ${n} रिपोर्ट | |
| web/src/live/LiveMap.tsx:72 |  |  | ऊपर चुने गए समय का जोखिम। समय: सामान्य सड़क गति (OSRM, OpenStreetMap), लाइव ट्रैफ़िक नहीं; जलभराव की देरी शामिल नहीं। | |
| web/src/live/LiveMap.tsx:73 |  |  | घुमाव / IMD रेन गेज, 24 घंटे की कुल बारिश / सिर्फ़ मौसम की जानकारी। 0.25° ग्रिड (लगभग 25 किमी), दैनिक कुल${prov ? ", अस्थायी" : ""} | |
| web/src/live/LiveMap.tsx:74 |  |  | समय | |
| web/src/live/LiveMap.tsx:181 |  |  | आपकी लोकेशन | |
| web/src/live/LiveMap.tsx:186 |  |  | चुनी गई जगह | |
| web/src/live/LiveMap.tsx:332 |  |  | <i className="inline-block h-2.5 w-2.5" style={{ background: col }} aria-hidden />{imdCategory(min)[lang].replace(/ rain$\| बारिश$/, "")} | |
| web/src/live/PlacePanel.tsx:33 |  |  | बंद करें / अभी का मौसम / महसूस / नमी / बारिश (पिछला घंटा) / हवा | |
| web/src/live/PlacePanel.tsx:34 |  |  | अगले 12 घंटे / अगले 3 दिन / Open-Meteo से लाइव, लिया गया / मौसम लोड नहीं हुआ। | |
| web/src/live/PlacePanel.tsx:35 |  |  | फिर कोशिश करें / लाइव मौसम लोड हो रहा है… | |
| web/src/live/PlacePanel.tsx:36 |  |  | ${d} का रीप्ले: IMD के रेन गेज में मापी गई बारिश (0.25° ग्रिड, सुबह 08:30 से 24 घंटे${prov ? ", अस्थायी" : ""}); तापमान, नमी, हवा और आसमान Open-Meteo आर्काइव से | |
| web/src/live/PlacePanel.tsx:37 |  |  | बारिश, 08:30 तक 24 घंटे (IMD) | |
| web/src/live/PlacePanel.tsx:38 |  |  | यहाँ आसपास जलभराव का जोखिम / MCG रिस्क इंजन MCG की सूची वाली जलभराव जगहों का आकलन करता है, हर गली का नहीं। ये इस जगह के सबसे पास की सूचीबद्ध जगहें हैं। | |
| web/src/live/PlacePanel.tsx:39 |  |  | ${km} किमी के अंदर MCG की कोई जलभराव जगह नहीं, इसलिए इस जगह का जोखिम स्तर नहीं है। इंजन सिर्फ़ MCG की सूची वाली जगहों का आकलन करता है। | |
| web/src/live/PlacePanel.tsx:40 |  |  | आसपास सबसे गंभीर: ${name} पर ${lv} (${d}) | |
| web/src/live/PlacePanel.tsx:41 |  |  | आसपास की दूसरी MCG जगहें / 2 किमी के अंदर लोगों की रिपोर्ट (48 घंटे) | |
| web/src/live/PlacePanel.tsx:42 |  |  | पिछले 48 घंटों में यहाँ पास कोई रिपोर्ट नहीं। / इस जगह के बारे में / कारण (MCG) / वार्ड | |
| web/src/live/PlacePanel.tsx:43 |  |  | ज़ोन / अनुमानित जगह (गाँव या सेक्टर का केंद्र), सटीक जगह नहीं। / बिना जाँची रिपोर्ट | |
| web/src/live/PlacePanel.tsx:44 |  |  | आज | |
| web/src/live/RiskCard.tsx:34 |  |  | यहाँ जलभराव का जोखिम / अनुमानित बारिश / सबसे ज़्यादा जोखिम / लगभग शुरुआत / क्यों / क्या करें | |
| web/src/live/RiskCard.tsx:35 |  |  | रिस्क इंजन के नतीजे लोड हो रहे हैं… / रिस्क इंजन के नतीजे लोड नहीं हुए, इसलिए अभी जोखिम का स्तर नहीं है। इसका मतलब यह नहीं कि यहाँ सुरक्षित है। | |
| web/src/live/RiskCard.tsx:36 |  |  | तकनीकी जानकारी (फ़ॉर्मूला, स्कोर, मॉडल) / स्तर कैसे तय होता है | |
| web/src/live/RiskCard.tsx:37 |  |  | जोखिम ${r} = ख़तरा ${h} × (${f} + ${+(1 - f).toFixed(2)} × संवेदनशीलता ${v}/100) | |
| web/src/live/RiskCard.tsx:38 |  |  | दायरा ${lo}–${hi}: MCG ने इस जगह का कारण नहीं बताया, इसलिए संवेदनशीलता एक दायरा है। | |
| web/src/live/RiskCard.tsx:39 |  |  | ख़तरे की श्रेणी / बारिश से ख़तरा | |
| web/src/live/RiskCard.tsx:40 |  |  | ख़तरा = 100 × (0.45 × ${i} + 0.35 × ${a} + 0.20 × ${an}) × (0.6 + 0.4 × ${w}) | |
| web/src/live/RiskCard.tsx:41 |  |  | तेज़ बौछारें (3 घंटे) / दिन भर की बारिश (24 घंटे) / असामान्य पैटर्न (Isolation Forest) / गीली ज़मीन (मिट्टी की नमी) | |
| web/src/live/RiskCard.tsx:42 |  |  | सबसे ज़्यादा जोखिम के घंटे पर: 3 घंटे में ${r3 ?? "–"} मिमी, 24 घंटे में ${r24 ?? "–"} मिमी, मिट्टी की नमी ${sm ?? "–"} m³/m³। | |
| web/src/live/RiskCard.tsx:43 |  |  | यह पैटर्न 2023–25 के मानसून के ${Math.floor(p * 100)}% घंटों से ज़्यादा असामान्य है। | |
| web/src/live/RiskCard.tsx:44 |  |  | इस जगह की संवेदनशीलता | |
| web/src/live/RiskCard.tsx:45 |  |  | `${v}/100 · ${tier}${rank ? ` · ${n} में ${rank}वाँ` : ""}`, | |
| web/src/live/RiskCard.tsx:46 |  |  | रैंक की स्थिरता: ${s} / प्रोफ़ाइल (K-Means) / मुख्य कारण | |
| web/src/live/RiskCard.tsx:47 |  |  | पक्की, निर्मित ज़मीन / MCG का दर्ज नाली कारण | |
| web/src/live/RiskCard.tsx:48 |  |  | इस स्तर पर MCG की कार्रवाई / मौसम मॉडल (हर एक अलग से) | |
| web/src/live/RiskCard.tsx:49 |  |  | दिखाया गया स्तर वह है जिस तक ज़्यादातर मॉडल पहुँचते हैं। मॉडलों की सहमति कोई सांख्यिकीय भरोसा नहीं है। | |
| web/src/live/RiskCard.tsx:50 |  |  | टिप्पणियाँ / इंजन / पूर्वानुमान जारी / मौसम डेटा लिया गया / तूफ़ान का ऐतिहासिक रीप्ले: | |
| web/src/live/RiskCard.tsx:51 |  |  | जोखिम के स्तर बारिश और जगह की संवेदनशीलता से तुलनात्मक गंभीरता हैं, जलभराव की संभावना नहीं। | |
| web/src/live/RiskCard.tsx:52 |  |  | प्रायोगिक: लाइव पूर्वानुमान अभी पर्याप्त असली जलभराव से जाँचे नहीं गए हैं। | |
| web/src/live/RiskCard.tsx:53 |  |  | दर्ज सैटेलाइट बारिश, बाद में इंजन से चलाई गई: उस समय किसी के पास यह पूर्वानुमान नहीं था। | |
| web/src/live/RiskCard.tsx:54 |  |  | ${n} घंटे का आकलन | |
| web/src/live/RiskCard.tsx:59 |  |  | 2026 की सैटेलाइट बारिश NASA का अस्थायी आँकड़ा है | |
| web/src/live/RiskCard.tsx:60 |  |  | मौसम ग्रिड के किनारे पर | |
| web/src/live/RiskCard.tsx:61 |  |  | संवेदनशीलता रैंक मान्यताओं के साथ बदलती है | |
| web/src/live/RiskCard.tsx:62 |  |  | MCG कारण अज्ञात, जोखिम एक दायरे में | |
| web/src/live/RiskCard.tsx:63 |  |  | मौसम डेटा नहीं | |
| web/src/live/RiskCard.tsx:64 |  |  | पूर्वानुमानित बारिश, मापी हुई नहीं | |
| web/src/live/RiskCard.tsx:65 |  |  | मौसम मॉडल असहमत हैं | |
| web/src/live/RiskCard.tsx:66 |  |  | एक मौसम मॉडल का डेटा नहीं | |
| web/src/live/RiskCard.tsx:67 |  |  | कुछ घंटों का आकलन नहीं हो सका (डेटा नहीं) | |
| web/src/live/weather.ts:120 |  |  | साफ़ आसमान / ज़्यादातर साफ़ / आंशिक बादल / घने बादल | |
| web/src/live/weather.ts:121 |  |  | कोहरा / जमता कोहरा / हल्की फुहार / फुहार | |
| web/src/live/weather.ts:122 |  |  | तेज़ फुहार / हल्की बारिश / बारिश / तेज़ बारिश | |
| web/src/live/weather.ts:123 |  |  | जमती बारिश / तेज़ जमती बारिश / हल्की बर्फ़ | |
| web/src/live/weather.ts:124 |  |  | बर्फ़ / भारी बर्फ़ / बर्फ़ के कण / हल्की बौछारें | |
| web/src/live/weather.ts:125 |  |  | बौछारें / तेज़ बौछारें / बर्फ़ की बौछारें | |
| web/src/live/weather.ts:126 |  |  | भारी बर्फ़ की बौछारें / आंधी-तूफ़ान / ओलों के साथ तूफ़ान | |
| web/src/live/weather.ts:127 |  |  | भारी ओलों के साथ तूफ़ान | |
| web/src/live/weather.ts:129 |  |  | अज्ञात | |
| web/src/sim.ts:11 |  |  | 23 अगस्त 2026 | |
