"""Match spoken commands to skills without calling the AI brain (instant and free).

route("weather in lahore") -> Command(skill="weather", args={"city": "lahore"}, ask={})
Anything that doesn't match goes to Gemini, which can still use every skill.
"""

import re
from dataclasses import dataclass, field

import skills

FILLER = re.compile(r"^(?:(?:hey|ok|okay|hi)\s+)?(?:(?:zen|xen|zenn)(?!\s+(?:mode|routine)\b)[\s,]*)?(?:please\s+|can you\s+|could you\s+|will you\s+|would you\s+)*", re.I)


@dataclass
class Command:
    skill: str
    args: dict = field(default_factory=dict)
    ask: dict = field(default_factory=dict)  # missing argument -> question to ask the user


def _seconds_to_minutes(g):
    """{'amount': '10', 'unit': 'seconds', ...} -> {'minutes': 0.1666, ...}"""
    text = (g.pop("amount", None) or "").lower()
    amount = 0.5 if text.startswith("half") else skills._number(text, 0) or 0
    unit = (g.pop("unit", None) or "minutes").lower()
    g["minutes"] = amount / 60 if unit.startswith("sec") else amount * 60 if unit.startswith("h") else amount
    return g


UNIT = r"(?P<amount>\d+(?:\.\d+)?|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|half an?) (?P<unit>seconds?|minutes?|mins?|hours?)"
_DAY = r"(?:today|tonight|tomorrow(?: morning| evening| night)?|day after tomorrow|(?:on |next |this )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))"
_CLOCK = r"(?:at )?\d{1,2}(?:[:.]\d{2})?(?: ?[ap]\.?m\.?)?"
WHEN = rf"(?:{_DAY} {_CLOCK}|{_CLOCK}(?: {_DAY})?|{_DAY})"   # 'tomorrow at 9am', 'at 5 pm', 'friday'

# (pattern, skill, fixed args, questions for missing args, optional prep function)
# Order matters: specific phrases first, catch-all "open"/"close"/"search" last.
ROUTES = [
    (r"\b(?:what can you do|what are your (?:skills|features)|help me|^help)$", "capabilities", {}, {}, None),
    (r"^(?:what(?:'s| is) the )?(?:current )?time(?: is it)?(?: now)?$|^what time is it|\bwhat(?:'s| is) (?:the |today'?s )?(?:date|day)\b|\bwhat day is (?:it|today)", "get_time_and_date", {}, {}, None),

    # the offline brain (local_brain.py) and the knowledge base (knowledge.py)
    (r"\b(?:set ?up|install|download) (?:the |your |my )?(?:offline|local) (?:brain|ai|model)\b", "setup_offline_brain", {}, {}, None),
    (r"\b(?:use|switch to|go to) (?:the |your )?(?:offline|local) (?:brain|ai|model|mode)\b|^go offline$", "choose_brain", {"mode": "offline"}, {}, None),
    (r"\b(?:use|switch to|go back to) (?:the )?(?:online (?:brain|ai|mode)|gemini)(?: only)?\b|^go online$", "choose_brain", {"mode": "online"}, {}, None),
    (r"\b(?:use|switch to) (?:the )?(?:automatic|auto) (?:brain|mode)\b", "choose_brain", {"mode": "auto"}, {}, None),
    (r"^(?:learn|read|study|add|remember) (?:the |my )?(?:file|document|pdf|notes? file|doc) (?P<file>.+?)(?: to (?:my|the) knowledge(?: base)?)?$", "learn_document", {}, {}, None),
    (r"\b(?:open|show) (?:my |the )?knowledge (?:folder|base folder)\b", "open_knowledge_folder", {}, {}, None),
    (r"\b(?:what(?:'s| is) in|list|show) (?:my |the )?(?:knowledge base|documents|knowledge)\b|^what documents do (?:i|you) have", "list_documents", {}, {}, None),
    (r"^(?:search|check|look in) (?:my |the )?(?:documents|notes|files|knowledge(?: base)?|lecture notes) (?:for|about) (?P<question>.+)$", "search_my_documents", {}, {}, None),
    (r"^(?:forget|remove|delete) (?:the )?document (?P<name>.+)$", "forget_document", {}, {}, None),
    # places (places.py): what's nearby, directions, traffic, maps
    (r"^(?:please )?show (?:me )?(?:it|that|the (?:route|way|directions)(?: to (?P<destination>.+?))?|(?:the )?(?:way|route|directions) to (?P<destination2>.+?)|(?P<destination3>.+?)) on (?:the |a )?map$",
     "show_on_map", {}, {}, lambda g: {"destination": g.get("destination") or g.get("destination3") or "it"}),
    (r"\b(?:how(?:'s| is) (?:the )?traffic|traffic|is there (?:any )?traffic) (?:to|on the way to|towards|for) (?P<destination>.+)$", "traffic", {}, {}, None),
    (r"\bhow (?:long|far) (?:would it take |will it take |does it take |is it )?(?:to |if i )?(?P<mode>walk|drive|cycle|bike)(?: there| to (?P<destination>.+?))?\??$", "directions", {}, {},
     lambda g: {"destination": g.get("destination") or "there",
                "mode": {"walk": "walking", "drive": "driving", "cycle": "cycling", "bike": "cycling"}[g["mode"]]}),
    (r"\b(?:(?:give me |get |show me )?(?:the )?(?:(?:shortest|fastest|quickest) (?:way|path|route)|(?:best )?(?:directions|route)) to|navigate to|take me to|how (?:do|can|should) (?:i|we) get to|how far (?:is it )?(?:to|is)|how long (?:is it|does it take|will it take|would it take) to(?: get to| go to| reach)?)"
     r" (?P<destination>.+?)(?: by (?P<mode>car|walking|foot|bike|bicycle|cycling)| on (?P<mode2>foot))?\??$", "directions", {}, {},
     lambda g: {**g, "mode": {"car": "driving", "foot": "walking", "bike": "cycling", "bicycle": "cycling"}.get(g.get("mode", ""), g.get("mode", "driving"))}),
    (r"^(?:(?:please )?(?:find|show|list|search for|look for|get|recommend|suggest|any|are there|is there|what are|tell me)(?: me)?(?: some| any| a| an| the| good)? )?"
     r"(?P<category>(?:[a-z']+ ?){0,4}?) ?(?:near me|nearby|around me|around here|close by|near here|in my area|close to me)\??$", "nearby_places", {}, {},
     lambda g: {"category": g.get("category") or "everything"}),
    (r"^(?:where(?:'s| is) the |find (?:me )?the |take me to the )?(?:nearest|closest) (?P<category>[a-z' ]{3,30})\??$", "nearby_places", {"count": 3}, {}, None),
    # eye contact (eyes.py): the particle entity follows your head through the webcam
    (r"\b(?:turn off|stop|end|disable) (?:the )?eye contact\b|\beye contact off\b|\bstop (?:looking|staring) at me\b", "eye_contact", {"on": False}, {}, None),
    (r"\b(?:turn on|start|enable) (?:the )?eye contact\b|^eye contact(?: on)?$|\blook at me\b|\bfollow me with your eyes\b", "eye_contact", {"on": True}, {}, None),
    # life and trust tools (life.py); before routines, so "incognito mode" isn't taken for a routine
    (r"\b(?:leave|exit|stop|end|turn off|close|quit|disable) (?:the )?incognito(?: mode)?\b|\bincognito (?:mode )?off\b", "incognito", {"on": False}, {}, None),
    (r"\bincognito\b|\bgo off the record\b", "incognito", {"on": True}, {}, None),
    (r"\b(?:turn off|stop|end|leave|disable|exit) (?:the )?quiet mode\b|\bquiet mode off\b", "quiet_mode", {"on": False}, {}, None),
    (r"^(?:turn on |start |enter |go into )?quiet mode(?: on)?$|\bdon'?t (?:interrupt|disturb) me\b", "quiet_mode", {"on": True}, {}, None),
    (r"\binterrupt me (?:at most |no more than |only |up to )?(?P<count>\d+|one|two|three|four|five|six|seven|eight|nine|ten|zero) times?(?: a| per| each| every)? day"
     r"|\binterrupt(?:ion)? budget (?:to |of |is )?(?P<count2>\d+)", "set_interrupt_budget", {}, {}, None),
    (r"\bwhat did i miss\b|\banything i missed\b|\bwhat did you hold back\b", "what_did_i_miss", {}, {}, None),
    (r"\bwhy did you (?:say|do|answer|suggest) (?:that|this)\b|^why(?: that| though)?$|\bhow did you (?:know|get) that\b|\bexplain (?:your|that) answer\b", "why_did_you_say_that", {}, {}, None),

    (r"\b(?:my )?prediction (?:about |that )?(?P<which>.+?) (?:didn'?t come true|did not come true|was wrong|didn'?t happen|failed)$", "resolve_prediction", {"came_true": False}, {}, None),
    (r"\b(?:my )?prediction (?:about |that )?(?P<which>.+?) (?:came true|was right|happened)$", "resolve_prediction", {"came_true": True}, {}, None),
    (r"\bprediction ledger\b|\bhow (?:accurate|calibrated|good) (?:am i|are my predictions)\b|\bcalibration score\b|^(?:show |read )?(?:me )?my predictions$", "prediction_ledger", {}, {}, None),
    (r"^i(?:'m| am) (?P<confidence>\d{1,3}) ?(?:%|percent) (?:sure|confident) (?:that )?(?P<claim>.+)", "predict", {}, {}, None),
    (r"^(?:i predict|my prediction is|prediction|i bet)(?: that)?:? (?P<claim>.+)", "predict", {}, {}, None),
    (r"^(?P<claim>i(?:'ll| will|'m going to| am going to) .+ by (?:the end of (?:the |this )?(?:day|week|month|year)|today|tonight|tomorrow|next \w+|"
     r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}(?:st|nd|rd|th)? (?:of )?[a-z]+|[a-z]+ \d{1,2}(?:st|nd|rd|th)?))$", "predict", {}, {}, None),

    (r"\b(?:show|read|list|what are|what's in)(?: me)? (?:my |the )?(?:rules|rulebook|rule book)\b|^(?:my )?rule ?book$", "list_rules", {}, {}, None),
    (r"\b(?:remove|delete|drop|cancel) (?:the )?rule (?:number )?(?:about )?(?P<which>.+)", "remove_rule", {}, {}, None),
    (r"^(?:add (?:a |this )?rule|new rule|make (?:it |this )?a rule|rule)(?: that)?:? (?P<rule>.+)", "add_rule", {}, {"rule": "What's the rule?"}, None),
    (r"^(?P<rule>(?:never(?! mind\b)|always ask (?:me )?(?:before|first)|don'?t ever) .+)", "add_rule", {}, {}, None),
    (r"^(?P<rule>don'?t (?:spend|pay|buy) (?:over|more than|above) .+)", "add_rule", {}, {}, None),

    (r"\b(?:how many|list|show|what are)(?: my)? (?:sealed )?(?:time )?capsules\b", "list_capsules", {}, {}, None),
    # "...future self on 1 january saying happy new year": the condition comes first
    (r"\b(?:time capsule|(?:message|letter|note) (?:to|for) (?:my )?future self) (?:to open |that opens |opening )?(?P<condition>(?:when|if|once|after|on|in|next) .+?),? (?:saying|that says|which says|and say) (?P<message>.+)$",
     "seal_capsule", {}, {}, None),
    (r"\b(?:time capsule|(?:message|letter|note) (?:to|for) (?:my )?future self)\b(?: that says)?:?(?: (?P<message>.+?))?"
     r"(?: (?:to open |open it |opening |that opens |to be opened |unlock(?:ing)? (?:it )?)?(?P<condition>(?:when|if|once|after) .+|on (?:\d|the \d|[a-z]+day\b|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec).*|in \d+ (?:days?|weeks?|months?|years?)|next (?:week|month|year)))?$",
     "seal_capsule", {}, {"message": "What should the message to your future self say?",
                          "condition": "When should it open? For example, when I get my first salary, or on 1 January."}, None),

    (r"^(?:remember|note|make a note) (?:about|for) (?P<person>[a-z]+)(?: that|:|,)? (?P<note>.+)", "note_person", {}, {}, None),
    (r"^(?:what do you know|what do i know|tell me|remind me) about (?P<person>[a-z]+)$", "about_person", {}, {},
     lambda g: g if __import__("life").known_person(g["person"]) else None),   # only people Zen knows; anything else goes to Gemini

    # briefing, routines, focus, dark mode
    (r"^(?:good morning|morning briefing|daily briefing|brief me|briefing)$|\bwhat(?:'s| is) my day (?:like|look like)", "daily_briefing", {}, {}, None),
    (r"\b(?:(?:turn|switch) (?P<pre>on|off) )?(?:to )?(?P<mode>dark|light) (?:mode|theme)(?: (?P<state>on|off))?", "dark_mode", {}, {},
     lambda g: {"on": (g["mode"].lower() == "dark") != ("off" in ((g.get("pre") or "").lower(), (g.get("state") or "").lower()))}),
    # "start a 25 minute focus session [on operating systems]", "start focus on physics [for 30 minutes]"
    (r"\b(?:start|begin) (?:a |an |the )?(?P<minutes>\d+)[ -]min(?:ute)?s? (?:focus|pomodoro|study)(?: session| timer)?"
     r"(?: (?:on|for) (?P<task>(?!\d)[a-z][\w ]*))?$", "start_focus", {}, {}, None),
    (r"\b(?:start|begin) (?:focus|focusing|studying) (?:on|for) (?P<task>(?!\d)[a-z][\w ]*?)(?: for (?P<minutes>\d+) minutes?)?$",
     "start_focus", {}, {}, None),
    # "start a focus session [on physics] [for 25 minutes] [on physics]"
    (r"\b(?:start|begin) (?:a |the )?(?:focus|pomodoro|study) (?:session|timer)(?: (?:on|for) (?P<task>(?!\d)[a-z][\w ]*?))?"
     r"(?: for (?P<minutes>\d+) minutes?)?(?: (?:on|for) (?P<task2>(?!\d)[a-z][\w ]*))?$", "start_focus", {}, {}, None),
    (r"\b(?:start|begin) (?:a |the )?(?:focus|pomodoro|study) (?:session|timer)(?: for (?P<minutes>\d+) minutes?)?|\bpomodoro\b", "start_focus", {}, {}, None),
    (r"\bfocus for (?P<minutes>\d+) minutes?", "start_focus", {}, {}, None),
    (r"\b(?:stop|end|cancel) (?:the |my )?(?:focus|pomodoro|study) (?:session|timer)", "stop_focus", {}, {}, None),
    (r"\b(?:how (?:much|long) (?:focus time|time) (?:is )?left(?: (?:in|on|for) (?:my |the |this )?(?:focus|session|focus session))?\??$|how long (?:until|till|before) (?:my |the )?break|time left (?:in|on) (?:my |the )?focus)", "focus_stats", {"period": "today"}, {}, None),
    (r"\bhow (?:long|much) (?:have i|did i) (?:focus|stud)(?:ied|y|ed)(?P<period> today| this week)?", "focus_stats", {}, {}, lambda g: {"period": "today" if "today" in (g.get("period") or "").lower() else "week"}),
    (r"\b(?:list|show|what are) (?:my )?routines", "list_routines", {}, {}, None),
    (r"^(?:start |begin |activate |enter |turn on )?(?:the )?(?P<name>[a-z]+(?: [a-z]+)?) (?:mode|routine)$", "start_routine", {}, {}, None),

    (r"\b(?:change|switch|set|use|make|go back|bring back)(?: to)?(?: (?:your|the|a|ur|my))? voice(?: to| into)?(?: an?| the| your)? (?P<voice>male|female|man|woman|girl|boy|lady|british|american|english|pakistani|desi|uk|us|usa|default|normal|old|previous|usual|ryan)\b(?: voice| one)?",
     "change_voice", {}, {}, None),
    (r"\b(?:go back to|use|bring back|switch back to) (?:your |the |my )?(?P<voice>normal|old|previous|usual|default|british|original) voice", "change_voice", {}, {}, None),
    (r"\b(?:speak|talk) (?:in|with|like) (?:an? )?(?P<voice>male|female|man|woman|girl|boy|british|american|pakistani|desi)(?: voice| accent)?\b", "change_voice", {}, {}, None),
    # timers, reminders, alarms
    (rf"\b(?:set )?(?:a )?timer (?:for )?{UNIT}(?: (?:for|called) (?P<label>.+))?", "set_timer", {}, {}, _seconds_to_minutes),
    (rf"\b{UNIT} timer(?: (?:for|called) (?P<label>.+))?", "set_timer", {}, {}, _seconds_to_minutes),
    (rf"\bremind me (?P<at>{WHEN}) (?:to |about )(?P<message>.+)$", "set_reminder", {}, {}, None),
    (rf"\bremind me (?:to |about )?(?P<message>.+?) (?P<at>{WHEN})$", "set_reminder", {}, {}, None),
    (rf"\bremind me (?:to |about )?(?P<message>.+?) in {UNIT}$", "set_reminder", {}, {}, _seconds_to_minutes),
    (rf"\bremind me in {UNIT}(?: to| about)? (?P<message>.+)", "set_reminder", {}, {}, _seconds_to_minutes),
    (r"\b(?:set (?:an |the )?alarm|wake me up)(?: for| at)? (?P<time>[\d:. ]+(?:[ap]\.?m\.?)?)", "set_alarm", {}, {}, None),
    (r"\b(?:what|which|list|show)(?: are)?(?: my)? (?:timers|reminders|alarms)", "list_reminders", {}, {}, None),
    (r"\bcancel (?:all )?(?:my )?(?:the )?(?:timers?|reminders?|alarms?)", "cancel_reminders", {}, {}, None),

    # camera, screenshots
    (r"\b(?:take|click|capture) (?:a |my )?(?:photo|picture|selfie|pic)\b", "take_photo", {}, {}, None),
    (r"\b(?:open|start|turn on) (?:the )?(?:web)?cam(?:era)?\b", "open_camera", {}, {}, None),
    (r"\b(?:close|stop|turn off) (?:the )?(?:web)?cam(?:era)?\b", "close_camera", {}, {}, None),
    (r"\b(?:take|capture) (?:a )?screen ?shot(?: (?:named|called) (?P<name>.+))?", "take_screenshot", {}, {}, None),

    # music and YouTube
    (r"\bplay (?:a )?(?:song|video|music) on youtube$", "play_on_youtube", {}, {"query": "What should I play on YouTube?"}, None),
    (r"\bplay (?P<query>.+?) on youtube", "play_on_youtube", {}, {}, None),
    (r"\bsearch (?P<query>.+?) on youtube", "youtube_search", {}, {}, None),
    (r"\b(?:search )?(?:on )?youtube (?:search )?(?:for )?(?P<query>.+)", "youtube_search", {}, {}, None),
    (r"\bsearch (?:on )?youtube$", "youtube_search", {}, {"query": "What should I search on YouTube?"}, None),
    (r"\bplay (?:some )?(?:music|songs?)$", "play_local_music", {}, {}, None),
    (r"\bplay (?:the )?song (?P<song>.+)", "play_local_music", {}, {}, None),
    (r"^(?:pause|resume|unpause|play)(?: the)?(?: music| song| video| playback)?$", "media_control", {"action": "play_pause"}, {}, None),
    (r"\b(?:next|skip)(?: the)? (?:song|track|video)|^next$|^skip$", "media_control", {"action": "next"}, {}, None),
    (r"\bprevious (?:song|track|video)|^previous$|\blast (?:song|track)", "media_control", {"action": "previous"}, {}, None),

    # volume, brightness, windows, power
    (r"\b(?:volume up|increase (?:the )?volume|turn (?:it|the volume) up|louder)\b", "set_volume", {"action": "up"}, {}, None),
    (r"\b(?:volume down|decrease (?:the )?volume|lower (?:the )?volume|turn (?:it|the volume) down|quieter)\b", "set_volume", {"action": "down"}, {}, None),
    (r"\b(?:un)?mute\b", "set_volume", {"action": "mute"}, {}, None),
    (r"\bbrightness (?:to |at )?(?P<level>\d+)", "set_brightness", {}, {}, None),
    (r"\b(?:increase|raise) (?:the )?brightness|brightness up\b", "set_brightness", {"level": "up"}, {}, None),
    (r"\b(?:decrease|lower|reduce|dim) (?:the )?(?:brightness|screen)|brightness down\b", "set_brightness", {"level": "down"}, {}, None),
    (r"\bswitch (?:the )?windows?\b", "window_action", {"action": "switch"}, {}, None),
    (r"\b(?:show (?:the )?desktop|minimi[sz]e (?:all|everything)(?: windows)?)\b", "window_action", {"action": "show_desktop"}, {}, None),
    (r"\bcancel (?:the )?(?:shutdown|restart)", "cancel_shutdown", {}, {}, None),
    (r"\b(?:shut ?down|turn off) (?:the |my )?(?:system|computer|pc|laptop)", "power_action", {"action": "shutdown"}, {}, None),
    (r"\brestart (?:the |my )?(?:system|computer|pc|laptop)", "power_action", {"action": "restart"}, {}, None),
    (r"\b(?:sleep (?:the |my )?(?:system|computer|pc|laptop)|put (?:the |my )?(?:system|computer|pc|laptop) to sleep)", "power_action", {"action": "sleep"}, {}, None),
    (r"\b(?:sign|log) (?:me )?out\b", "power_action", {"action": "sign_out"}, {}, None),
    (r"\block (?:the |my )?(?:system|computer|pc|laptop|screen)", "lock_computer", {}, {}, None),
    (r"\bempty (?:the )?(?:recycle bin|trash)", "empty_recycle_bin", {}, {}, None),

    # system information
    (r"\bsystem (?:info|information|status|report)|\b(?:cpu|ram|memory) usage|\bhow(?:'s| is) (?:my |the )?(?:computer|pc|laptop|system)", "system_status", {}, {}, None),
    (r"\bbattery\b", "battery_status", {}, {}, None),
    (r"\b(?:what(?:'s| is) using|top (?:apps|processes|programs))", "top_processes", {}, {}, None),
    (r"\bip address\b|\binternet connection\b|\bam i (?:online|connected)\b|\bwhich wi-?fi\b|\bwi-?fi (?:name|network)\b", "network_info", {}, {}, None),
    (r"\b(?:where am i|where i am|where we are|where are we|my location|current location)\b", "my_location", {}, {}, None),

    # weather and news
    (r"\b(?:forecast|weather this week|weather tomorrow)(?: (?:in|for|of|at) (?P<city>.+))?", "weather_forecast", {}, {},
     lambda g: {} if re.fullmatch(r"(?:this|the|next) (?:week|weekend|few days)|today|tomorrow|the next (?:\w+ )?days?|now", g.get("city", "").lower().rstrip("?")) or not g.get("city")
     else {"city": re.sub(r"\s+(?:this week|tomorrow|today)\??$", "", g["city"], flags=re.I)}),
    (r"^(?:(?:how|what)(?:'s| is) the )?(?!(?:what|how|whats|hows|is|the|today|current)\b)(?P<city>[a-z .]+?) weather$",
     "weather", {}, {}, None),
    (r"\b(?:weather|temperature)(?: like)?(?: today| now| outside)?(?: (?:in|of|for|at) (?P<city>[a-z .]+?))?(?: today| now)?$", "weather", {}, {}, None),
    (r"\b(?P<topic>tech|technology|sports?|cricket|football|business|science|health|ai|pakistan|world|gaming|entertainment) (?:news|headlines)\b", "news", {}, {},
     lambda g: {"topic": {"tech": "technology", "ai": "artificial intelligence", "sport": "sports"}.get(g["topic"].lower(), g["topic"])}),
    (r"\b(?:news|headlines)(?: today)?(?: (?:about|on|of|in|from|for|regarding) (?:the )?(?P<topic>.+?))?(?: today)?\??$", "news", {}, {},
     lambda g: {"topic": {"tech": "technology", "ai": "artificial intelligence"}.get(g.get("topic", "").lower(), g.get("topic", ""))} if g.get("topic") else {}),
    (r"\b(?:headlines|latest news)\b", "news", {}, {}, None),

    # words, translation, maths, money
    (r"\b(?:meaning of|define|definition of|what does) (?P<word>[a-z\-]+)(?: mean)?$", "define_word", {}, {}, None),
    (r"\btranslate (?P<text>.+?) (?:in|into|to) (?P<language>[a-z]+)$", "translate", {}, {}, None),
    (r"\btranslate$", "translate", {}, {"text": "What should I translate?", "language": "Which language?"}, None),
    (r"\bconvert (?P<amount>[\d,.]+) (?P<from_currency>[a-z ]+?) (?:to|into|in) (?P<to_currency>[a-z ]+)$", "convert_currency", {}, {}, None),
    (r"\b(?:calculate|compute|solve)(?: (?P<expression>.+))?$", "calculate", {}, {"expression": "Tell me the expression."}, None),
    (r"^(?:what is |what's )?(?P<expression>[\d(][\d\s.+\-*/^()x%a-z]*[\d)])$", "calculate", {}, {}, None),
    (r"\b(?:flip|toss) a coin\b", "flip_coin", {}, {}, None),
    (r"\broll (?:a |the )?(?:dice|die)\b", "roll_dice", {}, {}, None),
    (r"\bjoke\b", "tell_joke", {}, {}, None),

    # tasks, notes, memory
    (r"\badd (?P<task>.+?) to (?:my |the )?(?:(?:to ?-?do|task) list|tasks|to ?-?dos)\b", "add_task", {}, {}, None),
    (r"\badd (?:a )?(?:new )?task(?: (?:to )?(?P<task>.+))?", "add_task", {}, {"task": "What's the task?"}, None),
    (r"\b(?:complete|finish|remove|delete|tick off|done with|mark) task (?P<which>.+?)(?: as done)?$", "complete_task", {}, {}, None),
    (r"\b(?:clear|delete|empty) (?:all )?(?:my )?(?:the )?(?:tasks|to ?-?do list)", "clear_tasks", {}, {}, None),
    (r"\b(?:show|read|list|what are|tell me)(?: me)? (?:my |the )?(?:tasks|to ?-?do(?: list)?)|^(?:my )?to ?-?do list$|\bwhat(?:'s| is) on my (?:to ?-?do|task) list", "list_tasks", {}, {}, None),
    (r"\b(?:read|show|what are) (?:me )?(?:my |the )?notes\b", "read_notes", {}, {}, None),
    (r"\b(?:take|make|write|save|add) (?:a |down a )?note[:,]?(?: (?:that |saying )?(?P<text>.+))?", "save_note", {}, {"text": "What should I write?"}, None),
    (r"\b(?:close|exit|leave|hide) (?:the |my )?memory palace|^back to (?:the )?(?:core|main view)$", "close_memory_palace", {}, {}, None),
    (r"\b(?:show|open)(?: me)? (?:the |my )?(?:memory palace|memories|memory map)$|^memory palace$", "memory_palace", {}, {}, None),
    (r"\b(?:show me everything|tell me everything|tour my memories|walk me through (?:my memories|everything)) about (?P<topic>.+)", "memory_tour", {}, {}, None),
    (r"\b(?:how(?:'s| is) my (?:focus )?garden|show (?:me )?my (?:focus )?garden)", "focus_garden", {}, {}, None),
    (r"\bwhat (?:do|did) you (?:remember(?: about)?|know about(?= me\b| my\b))(?: (?:my|me|the)\b)?(?: (?P<query>.+))?|\bwhat have you remembered", "recall", {}, {}, None),
    (r"\bdo you remember\b(?: (?:my |about )?(?P<query>.+))?", "recall", {}, {}, None),
    (r"\bremember (?:that )?(?P<fact>.+)", "remember", {}, {}, None),
    (r"\bforget (?:that |about )?(?P<text>.+)", "forget", {}, {}, None),

    # messaging and social
    (r"\bsave (?:the )?(?:contact|number) (?:for |of )?(?P<name>[a-z ]+?) (?:as |is )?(?P<phone>\+[\d ]+)$", "save_contact", {}, {}, None),
    (r"\b(?:send )?(?:a )?whats ?app(?: message)?(?: to (?P<to>.+?))?(?: saying (?P<message>.+))?$", "send_whatsapp", {}, {"message": "What should the message say?"}, None),
    (r"\binstagram (?:profile )?(?:of |for )?(?P<username>\S+)$|\bprofile of (?P<username2>\S+) on instagram", "instagram_profile", {}, {}, None),
    (r"\b(?:instagram profile|profile on instagram)$", "instagram_profile", {}, {"username": "Please say the Instagram username."}, None),

    # clipboard, typing
    (r"\bcopy (?P<text>.+) to (?:the |my )?clipboard", "copy_to_clipboard", {}, {}, None),
    (r"\bclipboard\b", "read_clipboard", {}, {}, None),
    (r"^type (?:this |out )?(?P<text>.+)", "type_text", {}, {}, None),

    # Wikipedia and files
    (r"\b(?:search )?wikipedia (?:for |about |on )?(?P<topic>.+)", "wikipedia_summary", {}, {}, None),
    (r"(?:search )?(?:for )?(?P<topic>.+?) (?:on|from|in|according to) wikipedia$", "wikipedia_summary", {}, {}, None),
    (r"\b(?:find|locate|search for) (?:the |my |a )?(?:file|document|pdf) (?:named |called )?(?P<name>.+)", "find_file", {}, {}, None),

    # catch-alls: search, open, close
    (r"\b(?:search|google|look up)(?: on google)?(?: for)? (?P<query>.+?)(?: on google)?$", "google_search", {}, {}, None),
    (r"\b(?:open|launch|start|run) (?:up )?(?P<name>.+)", "open_anything", {}, {}, None),
    (r"\b(?:close|quit|kill|exit|shut) (?P<name>.+)", "close_app", {}, {}, None),
]

_COMPILED = [(re.compile(p), s, fixed, ask, prep) for p, s, fixed, ask, prep in ROUTES]


def _clean(text):
    text = re.sub(r"[!?,;\"]", "", str(text).strip()).rstrip(".").strip()
    text = FILLER.sub("", text).strip()
    return re.sub(r"\s+please$", "", text, flags=re.I)


def normalize(text):
    return _clean(text).lower()


def route(text):
    """Return a Command for `text`, or None if Gemini should handle it.

    Patterns match the lowercase text; arguments keep the user's own capitals ("finish AI assignment").
    """
    original = _clean(text)
    lower = original.lower()
    if len(lower) != len(original):  # rare letters whose lowercase changes length
        original = lower
    if not lower:
        return None
    for pattern, skill_name, fixed, ask, prep in _COMPILED:
        m = pattern.search(lower)
        if not m:
            continue
        args = {}
        for k, v in m.groupdict().items():
            if v and v.strip():
                args[k.rstrip("2")] = original[m.start(k):m.end(k)].strip()
        if prep:
            args = prep(args)
            if args is None:  # the prep decided this route doesn't apply after all
                continue
        args = {**fixed, **args}
        return Command(skill_name, args, {k: q for k, q in ask.items() if k not in args})
    return None


def split_commands(text):
    """'set a timer for 10 minutes and add milk to my tasks' -> both halves, when each half on its own
    is a different built-in command. Otherwise None ('add bread and butter to my tasks' stays whole)."""
    parts = re.split(r",? (?:and then|and also|then|and) ", _clean(text), maxsplit=1, flags=re.I)
    if len(parts) != 2 or min(len(p.split()) for p in parts) < 2:
        return None
    first, second = route(parts[0]), route(parts[1])
    if not first or not second or first.skill == second.skill:
        return None
    if first.skill in ("open_anything", "google_search", "web_search") or second.skill in ("open_anything", "google_search", "web_search"):
        return None   # "search for salt and pepper" is one search
    whole = route(text)
    if whole and whole.skill not in (first.skill, second.skill):
        return None   # the whole sentence means something else
    return parts


def execute(command):
    """Run a Command whose arguments are all filled in."""
    if command.skill == "open_anything":
        return skills.call(skills.open_anything, command.args)
    return skills.as_text(skills.run(command.skill, command.args))
