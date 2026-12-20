"""English symptom vocabulary. Labels describe observations, never diagnoses.

Patterns match whole expressions. Keep more specific phrases above their
shorter alternatives so one observation never creates two symptoms.
"""

SYMPTOMS = {
    "headache": (
        r"head[ -]?ach(?:e?s?|ing)|headaces?|head pain|pain (?:in|inside) (?:my |the )?head"
        r"|head (?:(?:is|has been|starts?|started|suddenly) ){0,2}(?:hurt(?:s|ing)?|throbbing|pounding)"
        r"|migraines?|thunder[ -]?clap(?: headache)?"
    ),
    "dizziness": (
        r"dizz?(?:y|iness|yness)|light[ -]?headed(?:ness)?"
        r"|vertigo|(?:room|world|head|everything) (?:is |keeps |starts? )?spinning"
    ),
    "blurred vision": (
        r"(?:blurred|blurry|hazy|fuzzy|unclear) (?:eye[ -]?)?(?:vision|sight)"
        r"|(?:vision|eyes?|eyesight|sight|things|everything) "
        r"(?:(?:is|are|got|gets?|looks?|seems?|went|has been|became|gone|suddenly) ){0,3}"
        r"(?:blurry|blurred|hazy|fuzzy)"
        r"|(?:can't|cannot|can not) see clearly|(?:trouble|difficulty) seeing"
    ),
    "double vision": r"double vision|see(?:ing)? double",
    "vision loss": (
        r"(?:loss of|lost|losing) (?:my |all )?(?:vision|sight|eyesight)"
        r"|(?:vision|sight) (?:loss|(?:has )?gone|went (?:black|dark))"
        r"|(?:can't|cannot|can not|unable to) see(?! (?:a |my |the )?(?:doctor|nurse|appointment))"
        r"|blindness|(?:gone|went|going) blind"
    ),
    "numbness": r"numb(?:ness|ed)?|lost sensation|loss of (?:feeling|sensation)",
    "tingling": r"tingl(?:e[sd]?|ing|y)|pins and needles",
    "weakness": r"weak(?:er|ness|ening)?|loss of strength",
    "paralysis": (
        r"paraly[sz](?:is|ed)|(?:can't|cannot|can not|not able to|unable to|couldn't) "
        r"(?:move|lift|raise|feel) (?:my |the |either |both )?(?:(?:left|right|one) )?"
        r"(?:arm|leg|hand|foot|side|face)s?"
    ),
    "facial droop": (
        r"facial droop(?:ing)?|(?:face|mouth|smile|lip) "
        r"(?:(?:is|was|looks|feels|has|started|suddenly) ){0,3}"
        r"(?:dropping|droop(?:s|ed|ing|y)?|sagging|uneven|crooked|lop[ -]?sided)"
        r"|(?:drooping|droopy|sagging|uneven|crooked|lop[ -]?sided) (?:face|mouth|smile|lip)"
        r"|droop(?:ing)? (?:of|on) (?:one side of )?(?:the |my )?face"
        r"|(?:can't|cannot|can not|unable to) smile"
    ),
    "slurred speech": (
        r"slurr?(?:ed|ing) (?:my |his |her |the )?(?:words|spee?ch)"
        r"|(?:speech|words|voice) (?:(?:is|are|was|were|sounds?|seems?|got|became|suddenly) ){0,3}"
        r"slurr?(?:ed|ing)|slurring"
    ),
    "speech difficulty": (
        r"speech difficulty|(?:trouble|difficulty|problems?|hard time) (?:with )?(?:speech|speaking|talking|finding words)"
        r"|(?:can't|cannot|can not|not able to|unable to|couldn't) (?:speak|talk|get (?:the |my )?words out)"
        r"(?! (?:english|hindi|bengali|tamil|spanish|to))"
    ),
    "loss of consciousness": (
        r"(?:loss of|lost|losing|lose) (?:my )?cons?ci?ousness|unconscious(?:ness)?"
        r"|(?:blacked|passed|pass|passing|blacking) out|black[ -]?outs?|unresponsive"
        r"|(?:not|isn't|is not) respond(?:ing)?"
    ),
    "fainting": r"faint(?:ing|ed)(?: spells?)?",
    "seizure": (
        r"sei[zs]u?res?|siezures?|convuls(?:ing|ions?)"
        r"|(?:having|had|suffered) (?:a )?fits?|shaking uncontrollably"
    ),
    "balance problems": (
        r"(?:loss of|lost|losing) (?:my )?(?:balance|coordination)"
        r"|balance (?:problems|issues)|off balance|out of balance|unsteady|stumbling"
        r"|(?:trouble|difficulty|problems?) (?:with )?(?:walking|coordination|balance)"
    ),
    "confusion": r"confusion|confused|disorientation|disoriented",
    "memory loss": r"memory (?:loss|problems|issues)|forgetful(?:ness)?|keep forgetting",
    "tremor": r"tremors?|trembling|shaking|shaky hands|hands? (?:is|are|feel|feels) shaky",
    "nausea": (
        r"nausea(?:ted)?|nauseous|feel(?:ing)? "
        r"(?:like (?:(?:i am|i'm) going to )?(?:vomit(?:ing)?|throw(?:ing)? up)|sick)"
    ),
    "vomiting": r"vomit(?:ing|ed)?|throwing up|threw up",
    "fatigue": r"fatigue(?:d)?|tired(?:ness)?|exhaust(?:ed|ion)",
    "neck pain": r"neck (?:pain|hurts)|pain in (?:my |the )?neck",
    "neck stiffness": r"stiff neck|neck stiffness|neck (?:is |feels )?stiff",
    "back pain": r"back (?:ache|pain|hurts)|backache|pain in (?:my |the )?back",
    "sensitivity to light": r"(?:sensitive|sensitivity) to light|light sensitivity|photophobia",
    "ringing in ears": r"ringing in (?:my |the )?ears?|tinnitus|ears? (?:are )?ringing",
    "difficulty swallowing": r"(?:difficulty|trouble) swallowing",
    "muscle spasms": r"(?:muscle )?(?:spasms?|twitching)",
    "sleep problems": r"insomnia|(?:difficulty|trouble) sleeping|sleep problems",
    "fever": r"fevers?|feverish",
}
