"""Monthly recipe updater: uses Anthropic API to regenerate recipes.py for the current season."""

import os
import sys
from datetime import date

MONTH_NAMES_IT = {
    1: "Gennaio", 2: "Febbraio", 3: "Marzo", 4: "Aprile",
    5: "Maggio", 6: "Giugno", 7: "Luglio", 8: "Agosto",
    9: "Settembre", 10: "Ottobre", 11: "Novembre", 12: "Dicembre",
}

SEASONS = {
    12: "inverno", 1: "inverno", 2: "inverno",
    3: "primavera", 4: "primavera", 5: "primavera",
    6: "estate", 7: "estate", 8: "estate",
    9: "autunno", 10: "autunno", 11: "autunno",
}

SEASONAL_INGREDIENTS = {
    "inverno": "cavolo nero, broccoli, cavolfiore, verza, porri (senza parte bianca piccante), finocchi, carciofi, radicchio, arance, mandarini, kiwi, spinaci, bietole",
    "primavera": "asparagi, piselli, fave, carciofi giovani, agretti, spinaci novelli, erbe aromatiche fresche, fragole, rabarbaro, lattuga, ravanelli",
    "estate": "pomodori, zucchine, melanzane, peperoni, cetrioli, fagiolini, mais, rucola, basilico, pesche, fichi, anguria, albicocche, more",
    "autunno": "zucca, funghi porcini, castagne, uva, pere, mele, radicchio, cavoletti di Bruxelles, patate dolci, noci, melograno, cachi",
}

PROMPT_TEMPLATE = """\
Sei un esperto cuoco italiano. Devi generare un database di ricette per il mese di {month_name} ({season}).

VINCOLI ASSOLUTI (rispettali sempre, senza eccezioni):
- ZERO aglio (garlic) in qualsiasi forma
- ZERO cipolla (onion) in qualsiasi forma — nemmeno scalogno, erba cipollina o porro nella parte bianca
- Ricette per 2 persone
- Ingredienti di stagione per {month_name}: {seasonal_ingredients}
- Attrezzatura disponibile: forno elettrico e piastra a induzione (NO fornello a gas, NO friggitrice)
- Cucina italiana o mediterranea

Genera esattamente:
- 15 ricette vegetariane VELOCI (≤15 minuti di preparazione totale inclusa cottura)
- 15 ricette vegetariane ELABORATE (20-45 minuti)
- 12 ricette NON vegetariane con pesce, frutti di mare o carne bianca (no salumi processati)

Per ogni ricetta fornisci:
- id: stringa snake_case breve (es. "risotto_zucca")
- name: nome in italiano
- prep_time_min: minuti totali (preparazione + cottura)
- is_vegetarian: true o false
- ingredients: lista di dict con {{"name": "...", "quantity": "...", "category": "..."}}
  categorie valide: verdure, latticini, legumi, pasta_riso, carne_pesce, dispensa, pane
- instructions: lista di stringhe (passi della ricetta, massimo 6 passi)
- servings: 2

Rispondi SOLO con codice Python valido, senza markdown, senza commenti extra.
Il codice deve definire una lista RECIPES con tutti gli oggetti Recipe costruiti tramite la funzione _i e il dataclass Recipe.

Usa questo formato esatto (mantieni le definizioni di _i, Recipe, Ingredient, CATEGORIES già esistenti — genera SOLO il corpo della lista RECIPES e le liste derivate alla fine):

RECIPES = [
    Recipe(
        id="esempio_id",
        name="Nome Ricetta",
        ingredients=[
            _i("ingrediente", "quantità", "categoria"),
        ],
        prep_time_min=10,
        is_vegetarian=True,
        instructions=[
            "Passo 1.",
            "Passo 2.",
        ],
    ),
    # ... altre 41 ricette ...
]

RECIPE_MAP = {{r.id: r for r in RECIPES}}
QUICK_VEGETARIAN = [r for r in RECIPES if r.is_vegetarian and r.is_quick]
VEGETARIAN = [r for r in RECIPES if r.is_vegetarian]
NON_VEGETARIAN = [r for r in RECIPES if not r.is_vegetarian]
"""

FILE_HEADER = '''"""Seasonal recipe database — auto-updated monthly by recipe_updater.py."""
from dataclasses import dataclass

CATEGORIES = {
    "verdure": "Verdure e Ortaggi",
    "latticini": "Latticini e Uova",
    "legumi": "Legumi",
    "pasta_riso": "Pasta, Riso e Cereali",
    "carne_pesce": "Carne e Pesce",
    "dispensa": "Dispensa",
    "pane": "Pane e Prodotti da Forno",
}


@dataclass
class Ingredient:
    name: str
    quantity: str
    category: str


@dataclass
class Recipe:
    id: str
    name: str
    ingredients: list
    prep_time_min: int
    is_vegetarian: bool
    instructions: list
    servings: int = 2

    @property
    def is_quick(self) -> bool:
        return self.prep_time_min <= 15


def _i(name: str, quantity: str, category: str) -> Ingredient:
    return Ingredient(name=name, quantity=quantity, category=category)


'''


def _build_prompt(month: int) -> str:
    season = SEASONS[month]
    return PROMPT_TEMPLATE.format(
        month_name=MONTH_NAMES_IT[month],
        season=season,
        seasonal_ingredients=SEASONAL_INGREDIENTS[season],
    )


def _call_claude(prompt: str) -> str:
    try:
        import anthropic
    except ImportError:
        raise RuntimeError("anthropic package not installed. Run: pip install anthropic")

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY environment variable not set")

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=8192,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text


def _validate_recipes_code(code: str) -> None:
    if "RECIPES" not in code:
        raise ValueError("Generated code does not contain RECIPES list")
    if "aglio" in code.lower() or "cipolla" in code.lower():
        raise ValueError("Generated code contains forbidden ingredient: aglio or cipolla")
    forbidden = ["__import__", "exec(", "eval(", "subprocess", "os.system"]
    for f in forbidden:
        if f in code:
            raise ValueError(f"Generated code contains forbidden token: {f}")


def update_recipes(month: int = None, dry_run: bool = False) -> str:
    """Generate new seasonal recipes for the given month and rewrite recipes.py.

    Returns the path to the updated file.
    """
    today = date.today()
    month = month or today.month

    print(f"Aggiornamento ricette per {MONTH_NAMES_IT[month]} ({SEASONS[month]})...")
    prompt = _build_prompt(month)

    print("Chiamata API Anthropic Claude...")
    recipes_body = _call_claude(prompt)

    if recipes_body.startswith("```"):
        lines = recipes_body.splitlines()
        recipes_body = "\n".join(
            line for line in lines
            if not line.startswith("```")
        )

    _validate_recipes_code(recipes_body)

    new_content = FILE_HEADER + recipes_body.strip() + "\n"

    recipes_path = os.path.join(os.path.dirname(__file__), "recipes.py")

    if dry_run:
        print("DRY-RUN: ricette generate ma NON scritte su disco.")
        print("--- ANTEPRIMA (prime 30 righe) ---")
        for line in new_content.splitlines()[:30]:
            print(line)
        return recipes_path

    with open(recipes_path, "w", encoding="utf-8") as f:
        f.write(new_content)

    print(f"recipes.py aggiornato con successo ({len(RECIPES_count(new_content))} ricette).")
    return recipes_path


def RECIPES_count(content: str) -> list:
    return [line for line in content.splitlines() if line.strip().startswith("Recipe(")]


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Aggiorna il database ricette stagionali")
    parser.add_argument("--month", type=int, default=None, help="Mese (1-12). Default: mese corrente.")
    parser.add_argument("--dry-run", action="store_true", help="Non scrive su disco.")
    args = parser.parse_args(argv)

    if args.month and not (1 <= args.month <= 12):
        print("Errore: --month deve essere tra 1 e 12", file=sys.stderr)
        return 1

    try:
        update_recipes(month=args.month, dry_run=args.dry_run)
        return 0
    except Exception as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
