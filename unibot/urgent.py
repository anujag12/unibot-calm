"""Recognise messages about an emergency, so that the student gets the right phone number at once.

This runs before everything else and never uses the language model. A false alarm costs a moment; a miss can cost much
more, so doubtful wording gets the warning. Everyday phrases that only sound alarming are listed in the tests."""

import re


def _any(*patterns):
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.I)


SELF_HARM = _any(
    r"\b(hurt|hurting|harm|harming|kill|killing|cut|cutting) my ?self\b(?! (some|a (break|coffee|slice|piece)))",
    r"\bself[- ]?harm", r"\bsuicid", r"\bend(ing)? (my (own )?life|it all)\b", r"\btak(e|ing) my own life\b",
    r"\b(don'?t|do not|no longer) want to (live|be alive|be here any ?more|exist)\b(?! (in|at|with|on|near|there|here|off|alone|far))", r"\bwant to die\b(?! my)", r"\bbetter off dead\b",
    r"\b(no|any|a) (point|reason|sense) (in|to|of|for)? ?(living|live|go on|going on|being alive|life)\b(?! (the|an?|with|in|at|to|exchange|trips?|here)\b)",
    r"\bwhy (should i|i should|do i|bother to) (even )?(keep |go on |be )?(living|alive|live)\b", r"\bi (was|were|am|'m) dead\b", r"\bhappier without me\b",
    r"\b(thinking|thought|think) (about|of) (ending (things|it|everything)|dying|death)\b", r"\bend(ing)? it all\b",
    r"\b(been|started|keep|am|i'm) cutting( again| my (arms?|legs?|wrists?))\W*$", r"\bcut(ting)? my wrists?\b",
    r"\bwish i (wasn'?t|weren'?t|was not|were not) (here|alive|born)\b", r"\bwant to disappear\b",
    r"\bcan'?t cope\b", r"\bcannot cope\b", r"\bcan'?t (go on|take it)( like this)? ?(any ?more|any longer)\b",
    r"\b(took|taken|swallowed) (too many|(all|a bunch|a lot|lots|loads|a handful|a whole \w+) ?(of )?(my |the |her |his |their )?|\d+ )\s?(sleeping )?(pills|tablets|medication|painkillers)\b", r"\boverdos",
    r"\bjump(ing)? (off|from|out of) (the|a|this) (roof|building|bridge|window|balcony)\b")

PERSON = r"(someone|somebody|student|friend|classmate|colleague|roommate|flatmate|person|girl|boy|guy|woman|man|professor|he|she|i|we)"
MEDICAL = _any(
    rf"\b{PERSON}('s| has| is| just| have|'ve)*( just)? (fainted|passed out|collapsed)\b(?! (their|the|of|laughing|with laughter|on the (sofa|bed|couch)))",
    r"\bunconscious\b", r"\bseizure\b", r"\b(not|isn'?t|stopped|can'?t|cannot) breath(e|ing)\b", r"\bheart attack\b", r"\bstroke symptoms\b",
    r"\bchok(ing|es)\b", r"\bbleeding (badly|a lot|heavily|everywhere|out)\b", r"\b(won'?t|doesn'?t|can'?t|not) stop (the )?bleeding\b",
    rf"\b{PERSON}('s| is) bleeding\b(?! money)", r"\b(isn'?t|is not|not) moving\b.*\b(fell|floor|ground)\b",
    r"\b(fell|floor|ground)\b.*\b(isn'?t|is not|not) moving\b", r"\b(badly|seriously) (hurt|injured)\b",
    rf"\b{PERSON}('s| is| got| was) (badly |seriously )?injured\b", r"\ballergic (shock|reaction)\b",
    r"\bnot (responding|responsive|waking up|conscious)\b.*\b(floor|ground)\b", rf"\b{PERSON}\b.{{0,40}}\b(floor|ground)\b.{{0,30}}\b(not|isn'?t|won'?t|doesn'?t) (respond\w*|wak\w*|react\w*|answer\w*)",
    r"\bhaving (a fit|an? (asthma|panic|epileptic) attack|a stroke|contractions)\b", r"\bchest pains?\b", r"\bpain in (my|his|her) chest\b",
    r"\b(hit|banged|smashed|cracked) (my|his|her|their) head\b", r"\b(fell|fallen|falling) (down|off|from) (the |a |some )?(stairs|steps|ladder|roof|window|balcony)\b",
    r"\b(cut|burn(ed|t)?|broke|injured) (my|his|her|their) (hand|finger|arm|leg|foot|face|head|knee|wrist|thumb|neck|back|skin)s? (badly|deeply|really bad|so bad)\b", r"\b(bad|deep) (cut|burn|wound)\b",
    r"\b(splash\w*|got|spray\w*|spilled|spilt)\b.{0,25}\b(in|into) (my|his|her|their) eyes?\b", r"\bpoisoned\b", r"\bneed(s)? an ambulance\b", r"\bcall an ambulance\b")

THREAT = _any(
    r"\b(has|have|with|holding|carrying|got|pulled) (a |an )?(knife|gun|pistol|rifle|machete|axe|weapon)\b", r"\b(been|was|were|got|being) (assaulted|attacked|mugged|raped)\b",
    r"\b(threaten(s|ed|ing)?|following|stalking|attacking|hitting) (me|us|her|him|someone|people)\b", r"\bbeing (followed|threatened|stalked)\b",
    r"\b(he|she|they|someone|somebody)\b.{0,25}\b(kill|hurt|beat|stab|shoot) (me|us|her|him)\b", r"\b(people|students|guys|men|women|they|two|three|some)\b.{0,20}\b(are|is|started|having) (a )?(physical )?(fight|fighting)\b(?! (for|against|over|with|climate|the))",
    r"\bbreak(ing)? into (my|the|a|our) (locker|car|office|room|building|lab|bike)\b", r"\b(touched|groped|grabbed) me\b", r"\bwithout (my )?consent\b",
    r"\b(there'?s|there is|this is|it'?s|have) an emergency\b(?! (exit|door|number|contact|light|lamp|button))", r"\bbomb\b(?! ?(shelter|cyclone))")

HOT = r"(socket|plug|outlet|charger|battery|lamp|cable|wire|laptop|projector|printer|computer|heater|fuse ?box|machine|monitor|radiator)s?"
DANGER = _any(
    r"^\W*fire\W*$", r"\bfire ?!", r"\b(on|catch(es|ing)?|caught) fire\b", r"^\W*fire (in|at|on) ",
    r"\bthere('?s| is) (a |an )?((big|small|huge|open|little) )?fire\b(?! ?(drill|exit|safety|door|alarm|pit|extinguisher|course|escape|fighter|department|blanket|assembly|place))",
    r"\bflames?\b", r"\bsmoke (everywhere|is|coming|comes|from|in|out|all over|filling)\b",
    r"\b(full of|see|seeing|is|lots of|some|black|white|thick|much|with) smoke\b",
    r"\b(is|are|was|'s|starts?|started|keeps?) (\w+ing (and )?)?(smoking|sparking|burning|melting|smouldering|crackling|exploding|exploded)\b(?! (allowed|permitted|hot|my|ok|okay|forbidden|banned|possible))",
    r"\bsmell(s|ed|ing)?\b.{0,30}\b(burn(ing|t|ed)?|smoke|gas|melt(ing|ed)|chemicals?)\b(?! station)",
    r"\b(burn(ing|t)|gas|melting|chemical|smoky) (smell|odou?r)\b", r"\bgas leak\b",
    r"\b(see|saw|are|with|making|throwing) sparks\b(?! lecture)", r"\bsparks (are|come|coming|from|fly|flying)\b",
    rf"\b{HOT} (is |are |gets? |looks? )?(\w+ )?(hot and (?!slow|noisy|loud)|melted|melting|scorched|charred|black and|red hot|burnt)\b",
    r"\b(exposed|bare|live) (electric(al)? )?(wires?|wiring|cables?)\b(?! tv)", r"\bopen (electric(al)? )?(wires?|wiring)\b",
    r"\b(frayed|damaged|torn)\b.{0,30}\b(copper|bare)\b", r"\b(see|seeing) (the )?(copper|bare wires?)\b",
    r"\bbattery\b.{0,30}\b(swell\w*|swollen|bulging|leaking|smok\w*)\b", r"\b(swollen|bulging) battery\b", r"\belectric(al)? shock\b", r"\belectrocuted\b", r"\bgot (a )?shock(ed)?\b.*\b(from|by|touch\w*)\b",
    r"\b(fire|emergency) (exit|door|escape)s?\b.{0,20}\b(block\w*|lock(ed)?|stuck|chained|shut|jammed|won'?t open|doesn'?t open)\b",
    r"\b(block(s|ed|ing)?|lock(s|ed|ing)?|obstruct\w*)\b.{0,25}\b(fire|emergency) (exit|door|escape)s?\b",
    r"\b(stuck|trapped)\b.{0,25}\b(in|inside) (the |a |an )?(lift|elevator)\b",
    r"\b(lift|elevator)\b.{0,25}\b(stuck|stopped|trapped)\b.{0,30}\b(people|person|someone|somebody|us|me|inside)\b",
    r"\b(chemical|acid|gas|mercury) (spill|leak)\b", r"\bspilled (acid|chemicals?|mercury)\b", r"\bexplosion\b")
WATER = _any(r"\b(leaks?|leaking|leakage|leaked|drips|dripping|flood(s|ed|ing)?|pouring|spilled|spilling|burst)\b",
             r"\bwater (is )?(all over|everywhere|on|onto|over|coming|near|next to|under)\b", r"\b(rain|water) (is )?(coming|running|getting) (through|in|into)\b",
             r"\bis (all |very |completely )?wet\b")
ELECTRIC = _any(r"\b(sockets?|power (strip|supply|cable|lead|socket|sockets|outlet|plug)|electric\w*|plugs?|outlets?|wires?|extension (lead|cord|cable)|fuse ?box|"
                r"servers?|cables?|computers|pcs)\b")

# General questions, not something that is happening now.
QUESTION_ONLY = _any(
    r"\b(can|may|could|am) i (allowed to )?(smoke|bring)\b", r"\bsmok(e|ing) (area|allowed|permitted|ban|zone)\b", r"^\W*is smoking\b", r"\ballowed to smoke\b",
    r"\bfire (drill|safety|alarm test|extinguisher|pit|course|regulations?)\b", r"\b(what|who) (should|do|can|would) (i|we)\b.{0,15}\b(if|when|in case)\b",
    r"\bin case of\b", r"^\W*(where|when|who) (is|are|can|do|does|teaches|gives)\b(?!.*\b(there is|there's|help)\b)", r"^\W*is there (a|an|any)\b.*\b(water|power)\b.*\band\b")

HARASSED = _any(r"\b(harass(ed|ing|es)?|bullied|bullies|bullying (me|him|her|us|my))\b",
                r"\b(i|me|my|he|she|they)\b.*\b(harassment|bullying)\b")
# Not clear enough for an alarm by itself. It decides only when no other answer is found, see webapp/server.py.
DOUBTFUL = _any(rf"\b({PERSON}|my|me|people|baby|child)\b.*\b(pills|overdose|pain|blood|bleed\w*|injur\w*|wound\w*|hurts?|dizzy|"
                r"unwell|vomit\w*|faint\w*|shaking|ambulance|police|scared|afraid|unsafe|danger\w*|emergency|hopeless|worthless)\b")

HARASSED_REPLY = (
    "I'm sorry this is happening to you.\n"
    "- If you feel unsafe now, call campus security on extension 1100, or 112 in an emergency.\n"
    "- The student counselling service is free and confidential: room A-012, open visit on Wednesday 13:00 to 15:00, "
    "or book by email.")
HELP_REPLY = (
    "I'm sorry you are feeling like this. You don't have to handle it alone.\n"
    "- If you are in danger right now, or have taken something, call the emergency number 112.\n"
    "- The student counselling service is free and confidential: room A-012, open visit on Wednesday 13:00 to 15:00, "
    "or book by email.\n"
    "If you can, tell someone near you how you feel. I am only a program, and a person can help you better.")
MEDICAL_REPLY = (
    "Call the emergency number 112 now.\n"
    "- Say where you are: building, floor and room.\n"
    "- Then call campus security on extension 1100, so that they can show the ambulance the way.\n"
    "- Stay with the person if it is safe.")
DOUBTFUL_REPLY = (
    "I am not sure I understood you. If someone is hurt or in danger, please don't wait for me:\n"
    "- Emergency number: 112.\n"
    "- Campus security: extension 1100.\n"
    "- Someone to talk to, free and confidential: student counselling, room A-012, open visit on Wednesday 13:00 to 15:00.\n"
    "If it is about something else, please say it in other words.")
DANGER_REPLY = (
    "This could be dangerous. Please don't wait for a repair ticket.\n"
    "- Get away from the danger and warn people nearby.\n"
    "- Call campus security now on extension 1100.\n"
    "- For a fire, an injured person or a threat, call 112.\n"
    "When everyone is safe, you can still report any damage here.")


def doubtful(message: str) -> bool:
    """A person and an injury, danger or despair are mentioned, but no clear emergency."""
    return bool(DOUBTFUL.search((message or "").replace("\u2019", "'")))


def warning(message: str):
    """The reply for an emergency, or None."""
    text = (message or "").replace("\u2019", "'")
    if SELF_HARM.search(text):
        return HELP_REPLY
    if MEDICAL.search(text):
        return MEDICAL_REPLY
    if THREAT.search(text):
        return DANGER_REPLY
    if HARASSED.search(text):
        return HARASSED_REPLY
    if QUESTION_ONLY.search(text):
        return None
    if DANGER.search(text) or (WATER.search(text) and ELECTRIC.search(text)):
        return DANGER_REPLY
    return None
