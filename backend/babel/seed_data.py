"""A sample library and test queries.

The links imitate what Babel would store after fetching a preview (title, caption,
author, page text). Their URLs are placeholders, so opening them won't work. Images are
drawn procedurally by seed.py, so the sample needs no downloads.

EVAL_QUERIES are deliberately vague and avoid the items' exact wording. They are scored
by scripts/eval.py (is the right item ranked first or in the top 5?).
"""

# key: (kind, fields, days_ago)
LINKS = {
    "fish_shirt": dict(
        source="instagram", site_name="Instagram", author="mira.makes",
        url="https://www.instagram.com/reel/SAMPLE-fish-shirt/",
        title="mira.makes on Instagram: fish applique tutorial 🐟",
        description="Turning a thrifted purple tee into a fishy masterpiece! Felt scraps + "
                    "blanket stitch, full steps in the video. Song: Bubblegum Bass - Lo-Fi Kids",
        body_text="#sewing #applique #upcycling #diyfashion #embroidery", days_ago=7),
    "sba_internship": dict(
        source="web", site_name="USAJOBS", author="U.S. Small Business Administration",
        url="https://www.usajobs.gov/job/SAMPLE-sba-intern",
        title="Student Trainee (Office of Advocacy) - U.S. Small Business Administration",
        description="Pathways internship program. Location: Washington, District of Columbia. "
                    "Open to current students. Summer term, paid.",
        body_text="Duties include research on regulatory impacts on small firms, drafting briefs. "
                  "JobPosting location Washington DC 20416", days_ago=21),
    "lohan_edit": dict(
        source="tiktok", site_name="TikTok", author="y2k.archive",
        url="https://www.tiktok.com/@y2k.archive/video/SAMPLE",
        title="mean girls era → courtroom era 🎬 #lindsaylohan #y2k #edit",
        description="2007 courthouse fit check. audio: distorted industrial remix",
        body_text="#y2kedit #celebrityedit #2000s #popculture", days_ago=40),
    "miso_salmon": dict(
        source="web", site_name="Weeknight Kitchen", author="Sam Ortiz",
        url="https://www.example-recipes.com/miso-butter-salmon",
        title="15-Minute Miso Butter Salmon",
        description="Sticky, savory salmon glazed with white miso, butter, honey and ginger.",
        body_text="Recipe ingredients: salmon fillets, white miso paste, butter, honey, ginger, "
                  "scallions, rice. Cuisine: Japanese-inspired. Category: dinner", days_ago=3),
    "forest_shrine": dict(
        source="artstation", site_name="ArtStation", author="k.oda.art",
        url="https://www.artstation.com/artwork/SAMPLE",
        title="Overgrown Shrine - Environment Concept",
        description="Personal piece exploring a forgotten shrine reclaimed by moss and roots. "
                    "Painted in Photoshop over a Blender blockout.",
        body_text="environment design, concept art, fantasy, game art", days_ago=60),
    "cottage_bedroom": dict(
        source="pinterest", site_name="Pinterest",
        url="https://www.pinterest.com/pin/SAMPLE-bedroom",
        title="Cozy attic bedroom with slanted ceilings and fairy lights",
        description="Cottagecore room inspo, quilt, dried flowers, wooden beams", days_ago=12),
    "bike_brakes": dict(
        source="youtube", site_name="YouTube", author="Spoke & Chain",
        url="https://www.youtube.com/watch?v=SAMPLEbike",
        title="How to Stop Squeaky Disc Brakes",
        description="Noisy brakes? We cover cleaning rotors, bedding in pads and alignment.",
        days_ago=95),
    "memhall": dict(
        source="wikipedia", site_name="Wikipedia",
        url="https://en.wikipedia.org/wiki/Memorial_Hall_(Harvard_University)",
        title="Memorial Hall (Harvard University)",
        description="High Victorian Gothic building honoring Harvard men who fought for the Union; "
                    "contains Annenberg Hall and Sanders Theatre.", days_ago=150),
    "stoic_thread": dict(
        source="x", site_name="X", author="@stoicnotes",
        url="https://x.com/stoicnotes/status/SAMPLE",
        title="Stoic Notes on X",
        description="You have power over your mind, not outside events. Realize this, and you "
                    "will find strength. A thread on Marcus Aurelius 🧵", days_ago=30),
    "reddit_plants": dict(
        source="reddit", site_name="Reddit", author="u/fernfriend",
        url="https://www.reddit.com/r/houseplants/comments/SAMPLE",
        title="My monstera finally has fenestrations! Care tips inside",
        description="Bright indirect light, chunky aroid mix, water when top 2 inches are dry.",
        days_ago=18),
    "pasta_reel": dict(
        source="instagram", site_name="Instagram", author="nonna.knows",
        url="https://www.instagram.com/reel/SAMPLE-pasta/",
        title="nonna.knows on Instagram: hand-rolled pici",
        description="Only flour, water and patience. Cacio e pepe to finish.", days_ago=5),
    "resume_tips": dict(
        source="web", site_name="Campus Career Office",
        url="https://www.example-careers.edu/resume-guide",
        title="Resume and cover letter guide for undergraduates",
        description="Action verbs, quantifying impact, one page, templates.", days_ago=25),
    "lofi_mix": dict(
        source="youtube", site_name="YouTube", author="Mellow Hours",
        url="https://www.youtube.com/watch?v=SAMPLElofi",
        title="rainy day lofi beats to study to",
        description="2 hours of mellow hip hop instrumentals with rain sounds", days_ago=2),
    "running_plan": dict(
        source="web", site_name="Stride Weekly",
        url="https://www.example-running.com/couch-to-5k",
        title="Couch to 5K: an 8-week beginner running plan",
        description="Walk-run intervals three times per week building to 30 minutes.", days_ago=70),
    "ghibli_food": dict(
        source="pinterest", site_name="Pinterest",
        url="https://www.pinterest.com/pin/SAMPLE-anime-food",
        title="Studio-style anime food illustrations",
        description="Hand-painted bento, ramen and bread scenes in soft watercolor anime style",
        days_ago=45),
    "tax_thread": dict(
        source="reddit", site_name="Reddit", author="u/numbersguy",
        url="https://www.reddit.com/r/personalfinance/comments/SAMPLE",
        title="Student here: do I need to file taxes for my summer job?",
        description="W-2 income under the standard deduction, refunds of withheld tax.", days_ago=200),
    "knit_hat": dict(
        source="tiktok", site_name="TikTok", author="@yarnloop",
        url="https://www.tiktok.com/@yarnloop/video/SAMPLE",
        title="beginner beanie in one evening #knitting",
        description="circular needles, chunky yarn, ribbed brim", days_ago=33),
    "telescope": dict(
        source="web", site_name="Backyard Sky",
        url="https://www.example-astro.com/first-telescope",
        title="Choosing your first telescope",
        description="Dobsonian vs refractor, aperture, what you can see from a city.", days_ago=120),
}

NOTES = {
    "gift_ideas": dict(
        title="Gift ideas for Nina's mom",
        body_text="She loves gardening and Korean dramas. Maybe a nice trowel set, a ceramic planter, "
                  "or a hand cream sampler.", days_ago=9),
    "point5": dict(
        title="Point 5 meeting",
        body_text="Meet the group by Annenberg / Memorial Hall steps before the Point 5 review. "
                  "Bring sketches and the clay prototype.", days_ago=14),
    "app_idea": dict(
        title="App idea",
        body_text="A plant watering reminder that reads soil moisture sensors over bluetooth.",
        days_ago=50),
    "quote": dict(
        title="Quote I liked",
        body_text="We read to know we are not alone. (C. S. Lewis, maybe? check source)", days_ago=80),
}

# Images are drawn by seed.py; descriptions are left blank on purpose, so search must
# rely on the image vectors (true cross-modal retrieval). The fake embedder can't do this.
IMAGES = {
    "night_sky": dict(title="IMG_2041", days_ago=6),
    "sunset_sea": dict(title="IMG_1877", days_ago=16),
    "forest": dict(title="IMG_0932", days_ago=28),
    "city_night": dict(title="PXL_20261102_221530", days_ago=34),
    "red_apple": dict(title="IMG_3310", days_ago=4),
    "snow_mountain": dict(title="IMG_0450", days_ago=90),
    "bar_chart": dict(title="Screenshot 2026-11-20 at 10.14.03", days_ago=16),
    "palette": dict(title="IMG_7781", days_ago=22),
    "phone_note": dict(title="Screenshot 2026-11-28 at 18.02.11", days_ago=8),
    "smiley": dict(title="IMG_5555", days_ago=11),
}

SHELVES = [
    dict(name="Recipes", description="food and cooking ideas to make at home", color="orange", icon="pot",
         members=["miso_salmon"]),
    dict(name="Career", description="jobs, internships, resumes", color="blue", icon="briefcase",
         members=["resume_tips"]),
    dict(name="Art inspiration", description="illustration, concept art, color and visual references",
         color="purple", icon="brush", members=["forest_shrine"]),
    dict(name="Crafts", description="sewing, knitting, handmade projects", color="green", icon="needle",
         members=[]),
]

# (query, expected item key, note)
EVAL_QUERIES = [
    ("reel where someone stitches a fish onto a purple t-shirt", "fish_shirt", "brief example"),
    ("sewing tutorial, purple shirt, a song in the background, saved a week ago on instagram", "fish_shirt", "brief example, follow-up detail"),
    ("job internships for the US small business administration in washington dc", "sba_internship", "brief example"),
    ("government internship in the capital for students", "sba_internship", "paraphrase"),
    ("edit of a 2000s pop star in court, grungy electronic music", "lohan_edit", "brief example"),
    ("japanese flavored fish dinner idea", "miso_salmon", "paraphrase"),
    ("mossy temple painting for my game world", "forest_shrine", "paraphrase"),
    ("warm cozy room inspiration with string lights", "cottage_bedroom", "paraphrase"),
    ("why are my bicycle brakes making noise", "bike_brakes", "question form"),
    ("that gothic building with sanders theatre", "memhall", "paraphrase"),
    ("marcus aurelius quote about controlling your mind", "stoic_thread", "paraphrase"),
    ("tips for a swiss cheese plant", "reddit_plants", "synonym (monstera)"),
    ("making noodles by hand", "pasta_reel", "paraphrase"),
    ("chill music for studying", "lofi_mix", "paraphrase"),
    ("present for nina's mother", "gift_ideas", "paraphrase"),
    ("it's for point 5, by annenberg or memorial hall", "point5", "brief example"),
    ("how to start jogging as a beginner", "running_plan", "paraphrase"),
    ("do students have to pay income tax", "tax_thread", "paraphrase"),
    ("knitting a winter hat", "knit_hat", "paraphrase"),
    # image-only items: no text at all, so only cross-modal retrieval can find these
    ("photo of the starry night sky", "night_sky", "image only"),
    ("the sun setting over the ocean", "sunset_sea", "image only"),
    ("pine trees in a forest", "forest", "image only"),
    ("city buildings at night with lit windows", "city_night", "image only"),
    ("a red apple", "red_apple", "image only"),
    ("snowy mountain peaks", "snow_mountain", "image only"),
    ("screenshot of a bar chart", "bar_chart", "image only"),
    ("pastel color palette swatches", "palette", "image only"),
    ("screenshot of a note about the dentist appointment", "phone_note", "image only (text in image)"),
    ("a yellow smiley face", "smiley", "image only"),
]
