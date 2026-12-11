"""Every sentence of El Corte and Tu semana — templates, never a model.

Zero AI by design: the stories quote numbers the domain measured, so the words
around them come from here, in Spanish and English, three or four variants per case.
The variant is picked by a stable hash of (user, period, key) — sha256, not Python's
salted `hash` — so re-running a month tells it the same way, while two users (or two
months) read different phrasings.

Formatting lives here too (money in the currency's minor unit, percentages, weekday
and month names) because it is part of how a sentence reads, not of what it says.
"""

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final
from uuid import UUID

from src.modules.assistant.application.services.small_purchases import round_half_up
from src.shared.domain.money import is_supported_currency, minor_unit_exponent

ES: Final[str] = "es"
EN: Final[str] = "en"
NBSP: Final[str] = "\u00a0"
MAX_NAME_IN_TEXT: Final[int] = 28
"""Names inside a sentence are clipped: a slide's text has a hard ceiling."""

MONTHS: Final[Mapping[str, tuple[str, ...]]] = {
    ES: (
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    ),
    EN: (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
}
WEEKDAYS: Final[Mapping[str, tuple[str, ...]]] = {
    ES: ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
    EN: ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
WEEKDAYS_PLURAL: Final[Mapping[str, tuple[str, ...]]] = {
    ES: ("lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"),
    EN: ("Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"),
}

LABELS: Final[Mapping[str, Mapping[str, str]]] = {
    "others": {ES: "Otros", EN: "Others"},
    "uncategorized": {ES: "Sin categoría", EN: "Uncategorized"},
}

# Trait chips: one phrasing each — they are labels, not sentences.
TRAITS: Final[Mapping[str, Mapping[str, str]]] = {
    "small_count": {ES: "{n} compras pequeñas", EN: "{n} small purchases"},
    "caps_held": {ES: "{held} de {total} topes", EN: "{held} of {total} caps held"},
    "saved_pct": {ES: "Guardaste el {pct}", EN: "Kept {pct}"},
    "weekend_pct": {ES: "Fin de semana: {pct}", EN: "Weekends: {pct}"},
    "fixed_pct": {ES: "Fijos: {pct}", EN: "Fixed: {pct}"},
    "antojos_growth": {ES: "Antojos +{pct}", EN: "Cravings +{pct}"},
    "expense_down": {ES: "{pct} menos que tu promedio", EN: "{pct} below your average"},
    "expense_up": {ES: "{pct} más que tu promedio", EN: "{pct} above your average"},
    "top_day": {ES: "{Days} intensos", EN: "Big {Days}"},
    "avg_per_day": {ES: "{amount} al día", EN: "{amount} a day"},
}

TEMPLATES: Final[Mapping[str, Mapping[str, tuple[str, ...]]]] = {
    # --- El Corte -------------------------------------------------------------------
    "month_line.first": {
        ES: (
            "{Month}, contado. Es tu primer mes: gastaste {total}.",
            "Tu primer mes, contado: {total} en {month}.",
            "{Month} es tu primer mes aquí. Salieron {total}.",
        ),
        EN: (
            "{Month}, told. It's your first month: you spent {total}.",
            "Your first month, told: {total} in {Month}.",
            "{Month} is your first month here. {total} went out.",
        ),
    },
    "month_line.plain": {
        ES: (
            "{Month}, contado: salieron {total}.",
            "Tu {month} en una línea: {total}.",
            "{Month}, contado. Gastaste {total}.",
        ),
        EN: (
            "{Month}, told: {total} went out.",
            "Your {Month} in one line: {total}.",
            "{Month}, told. You spent {total}.",
        ),
    },
    "month_line.second_more": {
        ES: (
            "Tu segundo mes: gastaste {pct} más que en {prev}.",
            "{Month}, contado. Dos meses y ya hay con qué comparar: {pct} más que {prev}.",
            "Con dos meses ya se ve la línea: {month} va {pct} por encima de {prev}.",
        ),
        EN: (
            "Your second month: you spent {pct} more than in {Prev}.",
            "{Month}, told. Two months in, there's a comparison: {pct} above {Prev}.",
            "Two months and the line shows: {Month} ran {pct} above {Prev}.",
        ),
    },
    "month_line.second_less": {
        ES: (
            "Tu segundo mes: gastaste {pct} menos que en {prev}.",
            "{Month}, contado. Dos meses y ya hay con qué comparar: {pct} menos que {prev}.",
            "Con dos meses ya se ve la línea: {month} va {pct} por debajo de {prev}.",
        ),
        EN: (
            "Your second month: you spent {pct} less than in {Prev}.",
            "{Month}, told. Two months in, there's a comparison: {pct} below {Prev}.",
            "Two months and the line shows: {Month} ran {pct} below {Prev}.",
        ),
    },
    "month_line.second_equal": {
        ES: (
            "Tu segundo mes: gastaste casi lo mismo que en {prev}.",
            "Dos meses y la línea casi no se mueve: {month} quedó como {prev}.",
            "{Month}, contado. Segundo mes, mismo ritmo que {prev}.",
        ),
        EN: (
            "Your second month: you spent about the same as in {Prev}.",
            "Two months and the line barely moves: {Month} matched {Prev}.",
            "{Month}, told. Second month, same pace as {Prev}.",
        ),
    },
    "month_line.more": {
        ES: (
            "{Month}, contado. Gastaste {pct} más que en {prev}.",
            "En {month} salió {pct} más que en {prev}.",
            "{Month} pesó más: {pct} por encima de {prev}.",
            "Tu {month} subió {pct} frente a {prev}.",
        ),
        EN: (
            "{Month}, told. You spent {pct} more than in {Prev}.",
            "{pct} more went out in {Month} than in {Prev}.",
            "{Month} weighed more: {pct} above {Prev}.",
            "Your {Month} rose {pct} against {Prev}.",
        ),
    },
    "month_line.less": {
        ES: (
            "{Month}, contado. Gastaste {pct} menos que en {prev}.",
            "En {month} salió {pct} menos que en {prev}.",
            "{Month} fue más liviano: {pct} por debajo de {prev}.",
            "Tu {month} bajó {pct} frente a {prev}.",
        ),
        EN: (
            "{Month}, told. You spent {pct} less than in {Prev}.",
            "{pct} less went out in {Month} than in {Prev}.",
            "{Month} was lighter: {pct} below {Prev}.",
            "Your {Month} dropped {pct} against {Prev}.",
        ),
    },
    "month_line.equal": {
        ES: (
            "{Month}, contado. Gastaste casi lo mismo que en {prev}.",
            "{Month} y {prev} quedaron casi iguales.",
            "Mismo ritmo que {prev}: {month} casi no se movió.",
        ),
        EN: (
            "{Month}, told. You spent about the same as in {Prev}.",
            "{Month} and {Prev} came out almost even.",
            "Same pace as {Prev}: {Month} barely moved.",
        ),
    },
    "income.saved": {
        ES: (
            "Te quedaron {left}: guardaste el {pct} de lo que entró.",
            "Entró {income} y salió {expense}. Te quedó el {pct}.",
            "De lo que entró, te quedó el {pct}: {left}.",
        ),
        EN: (
            "You kept {left}: {pct} of what came in.",
            "{income} came in and {expense} went out. You kept {pct}.",
            "Of what came in, you kept {pct}: {left}.",
        ),
    },
    "income.even": {
        ES: (
            "Salió casi todo lo que entró: te quedaron {left}.",
            "Entró {income} y salió casi lo mismo.",
            "Quedaste justo: lo que entró, salió.",
        ),
        EN: (
            "Almost everything that came in went out: you kept {left}.",
            "{income} came in and about the same went out.",
            "Right at the edge: what came in, went out.",
        ),
    },
    "income.over": {
        ES: (
            "Salió {over} más de lo que entró.",
            "Gastaste más de lo que entró: {over} por encima.",
            "Entró {income} y salió {expense}: {over} de más.",
        ),
        EN: (
            "{over} more went out than came in.",
            "You spent more than came in: {over} over.",
            "{income} came in and {expense} went out: {over} too much.",
        ),
    },
    "income.compare_up": {
        ES: (
            "En {prev} te quedó el {prev_pct}; este mes, más.",
            "Mejor que en {prev}, cuando te quedó el {prev_pct}.",
            "Subiste desde el {prev_pct} de {prev}.",
        ),
        EN: (
            "In {Prev} you kept {prev_pct}; this month, more.",
            "Better than {Prev}, when you kept {prev_pct}.",
            "Up from {prev_pct} in {Prev}.",
        ),
    },
    "income.compare_down": {
        ES: (
            "En {prev} te había quedado el {prev_pct}.",
            "Menos que en {prev}, cuando te quedó el {prev_pct}.",
            "En {prev} guardaste el {prev_pct}.",
        ),
        EN: (
            "In {Prev} you had kept {prev_pct}.",
            "Less than {Prev}, when you kept {prev_pct}.",
            "In {Prev} you kept {prev_pct}.",
        ),
    },
    "income.compare_same": {
        ES: ("Igual que en {prev}.", "Casi como en {prev}.", "Parecido a {prev}."),
        EN: ("Same as {Prev}.", "Much like {Prev}.", "Close to {Prev}."),
    },
    "categories.grew": {
        ES: (
            "{name} creció {pct} frente a tu promedio.",
            "Lo que más se movió: {name}, {pct} por encima de lo normal.",
            "{name} pesó {pct} más que en tus últimos tres meses.",
        ),
        EN: (
            "{name} grew {pct} over your average.",
            "The one that moved most: {name}, {pct} above normal.",
            "{name} weighed {pct} more than in your last three months.",
        ),
    },
    "categories.shrank": {
        ES: (
            "{name} bajó {pct} frente a tu promedio.",
            "{name} quedó {pct} por debajo de lo normal.",
            "Buena señal: {name} bajó {pct} frente a tus últimos tres meses.",
        ),
        EN: (
            "{name} dropped {pct} below your average.",
            "{name} came in {pct} under normal.",
            "Good sign: {name} fell {pct} against your last three months.",
        ),
    },
    "categories.top": {
        ES: (
            "Lo que más pesó: {name}, con {amount}.",
            "{name} se llevó {amount} este mes.",
            "En {name} se fue la mayor parte: {amount}.",
        ),
        EN: (
            "What weighed most: {name}, with {amount}.",
            "{name} took {amount} this month.",
            "Most of it went to {name}: {amount}.",
        ),
    },
    "small.main": {
        ES: (
            "{count} compras pequeñas sumaron {total}. Juntas son {days} de tu mes.",
            "Ninguna pasó de {threshold}, pero {count} juntas sumaron {total}.",
            "{count} compras de hasta {threshold}: {total}, lo que gastas en {days}.",
        ),
        EN: (
            "{count} small purchases added up to {total}. Together, {days} of your month.",
            "None went over {threshold}, but {count} of them added up to {total}.",
            "{count} purchases of up to {threshold}: {total}, what you spend in {days}.",
        ),
    },
    "small.repeated": {
        ES: (
            "La que más repetiste: «{label}», {n} veces.",
            "«{label}» se repitió {n} veces.",
            "Tu clásica: «{label}», {n} veces.",
        ),
        EN: (
            "Your most repeated: “{label}”, {n} times.",
            "“{label}” came back {n} times.",
            "Your classic: “{label}”, {n} times.",
        ),
    },
    "weekdays.ratio": {
        ES: (
            "Un {top} tuyo cuesta lo que {n} {low_plural}.",
            "Tu día más caro es el {top}: vale por {n} {low_plural}.",
            "Los {top_plural} pesan: uno cuesta lo que {n} {low_plural}.",
        ),
        EN: (
            "One of your {Top_plural} costs as much as {n} {Low_plural}.",
            "Your priciest day is {Top}: worth {n} {Low_plural}.",
            "{Top_plural} weigh in: one costs as much as {n} {Low_plural}.",
        ),
    },
    "weekdays.flat": {
        ES: (
            "Gastas parecido todos los días; el {top} va un poco arriba.",
            "Tus días se parecen: ninguno se dispara, el {top} apenas más.",
            "Semana pareja: el {top} es tu día más caro, por poco.",
        ),
        EN: (
            "You spend about the same every day; {Top} runs a bit higher.",
            "Your days look alike: none spikes, {Top} just a little more.",
            "An even week: {Top} is your priciest day, barely.",
        ),
    },
    "weekdays.zero_low": {
        ES: (
            "El {top} es tu día más caro; los {low_plural} no gastaste nada.",
            "Los {low_plural} son tu día tranquilo; el {top}, el más caro.",
            "Tu día más caro es el {top}. Los {low_plural}, cero.",
        ),
        EN: (
            "{Top} is your priciest day; on {Low_plural} you spent nothing.",
            "{Low_plural} are your quiet day; {Top}, the priciest.",
            "Your priciest day is {Top}. {Low_plural}: zero.",
        ),
    },
    "caps.all_held": {
        ES: (
            "Aguantaron todos: {held} de {total}.",
            "Tus {total} topes aguantaron.",
            "Ni uno se pasó: {held} de {total} aguantaron.",
        ),
        EN: (
            "All of them held: {held} of {total}.",
            "Your {total} caps held.",
            "Not one went over: {held} of {total} held.",
        ),
    },
    "caps.one_held": {
        ES: (
            "Tu tope de {name} aguantó.",
            "{name} aguantó el mes.",
            "Tu único tope, {name}, aguantó.",
        ),
        EN: (
            "Your {name} cap held.",
            "{name} made it through the month.",
            "Your one cap, {name}, held.",
        ),
    },
    "caps.one_over": {
        ES: (
            "{name} se pasó {over}.",
            "Tu tope de {name} se pasó por {over}.",
            "{name} no aguantó: {over} de más.",
        ),
        EN: (
            "{name} went {over} over.",
            "Your {name} cap went over by {over}.",
            "{name} didn't hold: {over} too much.",
        ),
    },
    "caps.some": {
        ES: (
            "Aguantaron {held} de {total}. {name} se pasó {over}.",
            "{held} de {total} aguantaron; {name} se pasó por {over}.",
            "Casi todos: {held} de {total}. El que no, {name}.",
        ),
        EN: (
            "{held} of {total} held. {name} went {over} over.",
            "{held} of {total} held; {name} went over by {over}.",
            "Almost all: {held} of {total}. The one that didn't: {name}.",
        ),
    },
    "caps.none": {
        ES: (
            "Ninguno aguantó este mes; {name} fue el que más se pasó.",
            "Los {total} topes se pasaron; {name}, por {over}.",
            "Mes difícil para tus topes: ninguno aguantó.",
        ),
        EN: (
            "None held this month; {name} went over the most.",
            "All {total} caps went over; {name}, by {over}.",
            "A hard month for your caps: none held.",
        ),
    },
    "fixed.plain": {
        ES: (
            "Este mes se cobraron solos {monthly}: el {pct} de lo que gastaste.",
            "{monthly} se fueron en cobros fijos, el {pct} de tu mes.",
            "Lo que se cobra solo: {monthly}, el {pct} de tu gasto.",
        ),
        EN: (
            "This month {monthly} charged itself: {pct} of what you spent.",
            "{monthly} went to fixed charges, {pct} of your month.",
            "What charges itself: {monthly}, {pct} of your spending.",
        ),
    },
    "fixed.with_new": {
        ES: (
            "Este mes se cobraron solos {monthly}: el {pct} de lo que gastaste. Entró {new}.",
            "{monthly} se fueron en cobros fijos, el {pct} de tu mes. Nuevo: {new}.",
            "Lo fijo fue {monthly}, el {pct} del mes. Se sumó {new}.",
        ),
        EN: (
            "This month {monthly} charged itself: {pct} of what you spent. New: {new}.",
            "{monthly} went to fixed charges, {pct} of your month. {new} joined.",
            "Fixed charges were {monthly}, {pct} of the month. Added: {new}.",
        ),
    },
    "mode.hormiga": {
        ES: (
            "Lo tuyo fueron las compras pequeñas, una tras otra.",
            "Poquito a poquito: tu mes se fue en compras pequeñas.",
            "Tu mes tuvo hormigas: muchas compras chiquitas.",
        ),
        EN: (
            "Your thing was small purchases, one after another.",
            "Little by little: your month went into small purchases.",
            "Your month had ants: lots of tiny purchases.",
        ),
    },
    "mode.mano_firme": {
        ES: (
            "Tus topes aguantaron, todos.",
            "Pusiste límites y los cumpliste.",
            "Mano firme: cada tope en su sitio.",
        ),
        EN: (
            "Your caps held, every one.",
            "You set limits and kept them.",
            "Steady hand: every cap in place.",
        ),
    },
    "mode.mano_firme_saved": {
        ES: (
            "Tus topes aguantaron y guardaste el {pct}.",
            "Pusiste límites, los cumpliste y te quedó el {pct}.",
            "Mano firme: cada tope en su sitio y el {pct} guardado.",
        ),
        EN: (
            "Your caps held and you kept {pct}.",
            "You set limits, kept them, and kept {pct} too.",
            "Steady hand: every cap in place and {pct} kept.",
        ),
    },
    "mode.fin_de_semana": {
        ES: (
            "El fin de semana se llevó el {pct} de tu mes.",
            "Sábados y domingos mandaron: el {pct} de tu gasto.",
            "Tu plata vive el fin de semana: {pct} del mes.",
        ),
        EN: (
            "Weekends took {pct} of your month.",
            "Saturdays and Sundays ruled: {pct} of your spending.",
            "Your money lives on weekends: {pct} of the month.",
        ),
    },
    "mode.piloto_automatico": {
        ES: (
            "El {pct} de tu mes se fue en cobros fijos.",
            "Tu mes corrió en automático: {pct} en cobros que se hacen solos.",
            "Lo fijo mandó: {pct} de lo que gastaste.",
        ),
        EN: (
            "{pct} of your month went to fixed charges.",
            "Your month ran on autopilot: {pct} in charges that happen on their own.",
            "Fixed charges ruled: {pct} of what you spent.",
        ),
    },
    "mode.antojos": {
        ES: (
            "Los antojos crecieron {pct} frente a tu promedio.",
            "Domicilios y salidas subieron {pct} este mes.",
            "Mes de antojos: {pct} más que lo normal.",
        ),
        EN: (
            "Cravings grew {pct} over your average.",
            "Delivery and eating out rose {pct} this month.",
            "A month of cravings: {pct} more than usual.",
        ),
    },
    "mode.ahorro": {
        ES: (
            "Gastaste {pct} menos que tu promedio de tres meses.",
            "Mes de ahorro: {pct} por debajo de lo normal.",
            "Bajaste el ritmo: {pct} menos que de costumbre.",
        ),
        EN: (
            "You spent {pct} less than your three-month average.",
            "A saving month: {pct} under normal.",
            "You slowed down: {pct} less than usual.",
        ),
    },
    "next_month.items": {
        ES: (
            "{Month} ya tiene {total} comprometidos.",
            "Para {month} ya hay {total} en cobros fijos.",
            "{Month} arranca con {total} que se cobran solos.",
        ),
        EN: (
            "{Month} already has {total} committed.",
            "For {Month}, {total} in fixed charges is already set.",
            "{Month} starts with {total} that charges itself.",
        ),
    },
    "next_month.play_only": {
        ES: (
            "Para {month}, una jugada.",
            "Una cosa para {month}.",
            "{Month} empieza con una jugada.",
        ),
        EN: ("For {Month}, one move.", "One thing for {Month}.", "{Month} starts with a move."),
    },
    "share.main": {
        ES: (
            "Tu {month} en una tarjeta. Sin montos.",
            "Comparte tu {month}: solo porcentajes, nunca tu plata.",
            "Así se ve tu {month} para compartir.",
        ),
        EN: (
            "Your {Month} on a card. No amounts.",
            "Share your {Month}: percentages only, never your money.",
            "This is your {Month}, ready to share.",
        ),
    },
    # --- Tu semana ------------------------------------------------------------------
    "week_cover.first": {
        ES: (
            "Tu semana, contada: {total}.",
            "Esta semana salieron {total}.",
            "Tu semana en una cifra: {total}.",
        ),
        EN: (
            "Your week, told: {total}.",
            "{total} went out this week.",
            "Your week in one number: {total}.",
        ),
    },
    "week_cover.more": {
        ES: (
            "Tu semana, contada: {total}, un {pct} más que tu semana normal.",
            "{total} esta semana: {pct} por encima de lo normal.",
            "Semana más pesada: {total}, {pct} más que de costumbre.",
        ),
        EN: (
            "Your week, told: {total}, {pct} more than a normal week.",
            "{total} this week: {pct} above normal.",
            "A heavier week: {total}, {pct} more than usual.",
        ),
    },
    "week_cover.less": {
        ES: (
            "Tu semana, contada: {total}, un {pct} menos que tu semana normal.",
            "{total} esta semana: {pct} por debajo de lo normal.",
            "Semana más liviana: {total}, {pct} menos que de costumbre.",
        ),
        EN: (
            "Your week, told: {total}, {pct} less than a normal week.",
            "{total} this week: {pct} below normal.",
            "A lighter week: {total}, {pct} less than usual.",
        ),
    },
    "week_cover.equal": {
        ES: (
            "Tu semana, contada: {total}, como una semana normal.",
            "{total} esta semana: justo lo de costumbre.",
            "Semana de siempre: {total}.",
        ),
        EN: (
            "Your week, told: {total}, just like a normal week.",
            "{total} this week: right on your usual.",
            "A typical week: {total}.",
        ),
    },
    "week_days.with_top": {
        ES: (
            "El {day} se llevó el {pct}. Sin «{label}», tu semana fue de {without}.",
            "El {day} pesó el {pct} de tu semana, casi todo «{label}». Sin eso: {without}.",
            "Un gasto marcó la semana: «{label}», el {day}. Sin él, {without}.",
        ),
        EN: (
            "{Day} took {pct}. Without “{label}”, your week was {without}.",
            "{Day} weighed {pct} of your week, mostly “{label}”. Without it: {without}.",
            "One expense marked the week: “{label}” on {Day}. Without it, {without}.",
        ),
    },
    "week_days.plain": {
        ES: (
            "El {day} se llevó el {pct} de tu semana.",
            "Tu día más pesado fue el {day}: {pct} de la semana.",
            "El {day} mandó: {pct} de lo que gastaste.",
        ),
        EN: (
            "{Day} took {pct} of your week.",
            "Your heaviest day was {Day}: {pct} of the week.",
            "{Day} ruled: {pct} of what you spent.",
        ),
    },
    "week_categories.several": {
        ES: (
            "{names}: el {pct} de tu semana.",
            "Lo que más pesó: {names}, el {pct}.",
            "{names} se llevaron el {pct} de la semana.",
        ),
        EN: (
            "{names}: {pct} of your week.",
            "What weighed most: {names}, {pct}.",
            "{names} took {pct} of the week.",
        ),
    },
    "week_categories.one": {
        ES: (
            "{names} se llevó el {pct} de tu semana.",
            "Lo que más pesó: {names}, el {pct}.",
            "Casi todo fue {names}: el {pct} de la semana.",
        ),
        EN: (
            "{names} took {pct} of your week.",
            "What weighed most: {names}, {pct}.",
            "It was mostly {names}: {pct} of the week.",
        ),
    },
    "week_categories.small": {
        ES: (
            "Además, {n} compras pequeñas que sumaron {total}.",
            "Y {n} compras pequeñas: {total}.",
            "Aparte, {n} compras pequeñas por {total}.",
        ),
        EN: (
            "Plus {n} small purchases adding up to {total}.",
            "And {n} small purchases: {total}.",
            "On the side, {n} small purchases for {total}.",
        ),
    },
    "week_caps.over": {
        ES: (
            "{name} ya pasó su tope.",
            "{name} ya se pasó este mes.",
            "El tope de {name} ya no da más.",
        ),
        EN: (
            "{name} is already over its cap.",
            "{name} already went over this month.",
            "The {name} cap is spent.",
        ),
    },
    "week_caps.runs_out": {
        ES: (
            "{name} se acaba el {date} a este ritmo.",
            "A este ritmo, {name} se acaba el {date}.",
            "Ojo con {name}: se acaba el {date}.",
        ),
        EN: (
            "{name} runs out on {date} at this pace.",
            "At this pace, {name} runs out on {date}.",
            "Watch {name}: it runs out on {date}.",
        ),
    },
    "week_caps.fine": {
        ES: (
            "Tus topes van bien.",
            "Por ahora, todos tus topes alcanzan.",
            "Tus topes aguantan a este ritmo.",
        ),
        EN: (
            "Your caps are on track.",
            "For now, all your caps last.",
            "Your caps hold at this pace.",
        ),
    },
    "upcoming.items": {
        ES: (
            "Esta semana se cobran {total}. Después te quedan {per_day} al día hasta el {until}.",
            "Se vienen {total} en cobros esta semana; quedan {per_day} al día hasta el {until}.",
            "Esta semana salen {total} solos. Para lo demás: {per_day} al día hasta el {until}.",
        ),
        EN: (
            "{total} gets charged this week. After that, {per_day} a day through {until}.",
            "{total} in charges this week; {per_day} a day left through {until}.",
            "{total} goes out on its own this week. For the rest: {per_day} a day to {until}.",
        ),
    },
    "upcoming.no_items": {
        ES: (
            "Esta semana no se cobra nada fijo. Te quedan {per_day} al día hasta el {until}.",
            "Semana sin cobros fijos: {per_day} al día hasta el {until}.",
            "Nada se cobra solo esta semana. Tienes {per_day} al día hasta el {until}.",
        ),
        EN: (
            "No fixed charges this week. You have {per_day} a day through {until}.",
            "A week without fixed charges: {per_day} a day through {until}.",
            "Nothing charges itself this week. {per_day} a day through {until}.",
        ),
    },
    "upcoming.tight": {
        ES: (
            "Lo libre en tus cuentas no alcanza para lo que falta hasta el {until}.",
            "Ojo: lo que tienes libre no cubre hasta el {until}.",
            "Hasta el {until}, lo libre se queda corto.",
        ),
        EN: (
            "What's free in your accounts doesn't cover what's left through {until}.",
            "Heads up: your free money falls short of {until}.",
            "Through {until}, the free money runs short.",
        ),
    },
    "week_play.applied_new": {
        ES: (
            "La semana pasada cumpliste tu jugada. Una cosa más para esta.",
            "Hiciste la jugada pasada. Ahora, otra.",
            "Jugada cumplida. Va la de esta semana.",
        ),
        EN: (
            "Last week you made your move. One more for this one.",
            "You did last week's move. Now, another.",
            "Move done. Here's this week's.",
        ),
    },
    "week_play.applied_only": {
        ES: (
            "La semana pasada cumpliste tu jugada.",
            "Hiciste la jugada pasada: bien ahí.",
            "Jugada cumplida.",
        ),
        EN: ("Last week you made your move.", "You did last week's move: nice.", "Move done."),
    },
    "week_play.open_new": {
        ES: (
            "La jugada pasada sigue ahí. Y una nueva para esta semana.",
            "Quedó pendiente la anterior; va una para esta semana.",
            "Una cosa para esta semana, y la pasada sigue esperando.",
        ),
        EN: (
            "Last week's move is still there. And a new one for this week.",
            "The last one is pending; here's one for this week.",
            "One thing for this week, and last week's is still waiting.",
        ),
    },
    "week_play.open_only": {
        ES: (
            "La jugada pasada sigue ahí, esperándote.",
            "Quedó pendiente la jugada de la semana pasada.",
            "Tu jugada anterior sigue abierta.",
        ),
        EN: (
            "Last week's move is still there, waiting.",
            "Last week's move is still pending.",
            "Your previous move is still open.",
        ),
    },
    "week_play.new_only": {
        ES: (
            "Una cosa para esta semana.",
            "Tu jugada de la semana.",
            "Esto te propongo esta semana.",
        ),
        EN: (
            "One thing for this week.",
            "Your move for the week.",
            "Here's my pick for this week.",
        ),
    },
    # --- Jugadas --------------------------------------------------------------------
    "play.set_category_cap": {
        ES: (
            "Ponle un tope de {target} al mes a {category}.",
            "Un tope de {target} al mes para {category} te da control.",
            "Prueba con {target} al mes para {category}.",
        ),
        EN: (
            "Put a {target} monthly cap on {category}.",
            "A {target} monthly cap on {category} gives you control.",
            "Try {target} a month for {category}.",
        ),
    },
    "play.set_category_cap.no_caps": {
        ES: (
            "Aún no tienes topes: empieza con {target} al mes para {category}.",
            "Tu primer tope: {target} al mes para {category}.",
            "Sin topes todavía. {category} es buen comienzo: {target} al mes.",
        ),
        EN: (
            "No caps yet: start with {target} a month for {category}.",
            "Your first cap: {target} a month for {category}.",
            "No caps so far. {category} is a good start: {target} a month.",
        ),
    },
    "play.set_category_cap.small": {
        ES: (
            "Ponle un tope de {target} al mes a {category}: "
            "es lo que más se repite en tus compras pequeñas.",
            "{category} es lo que más se repite en lo hormiga y no tiene tope. "
            "Prueba con {target} al mes.",
            "Un tope de {target} al mes para {category}, lo que más repites en compras pequeñas.",
        ),
        EN: (
            "Put a {target} monthly cap on {category}: it repeats most in your small purchases.",
            "{category} repeats most in your small purchases and has no cap. Try {target} a month.",
            "A {target} monthly cap on {category}, your most repeated small purchase.",
        ),
    },
    "play.raise_category_cap": {
        ES: (
            "Sube el tope de {category} de {current} a {target}: el que tenías se quedó corto.",
            "{category} pide más: pasa su tope de {current} a {target}.",
            "Ajusta {category} a {target}; {current} no alcanzó.",
        ),
        EN: (
            "Raise the {category} cap from {current} to {target}: the old one fell short.",
            "{category} needs more: move its cap from {current} to {target}.",
            "Set {category} to {target}; {current} wasn't enough.",
        ),
    },
    "play.set_month_cap": {
        ES: (
            "Ponle un techo de {target} a todo el mes.",
            "Un solo número para el mes: {target}.",
            "Prueba con un techo mensual de {target}.",
        ),
        EN: (
            "Put a {target} ceiling on the whole month.",
            "One number for the month: {target}.",
            "Try a monthly ceiling of {target}.",
        ),
    },
    "play.contribute_goal": {
        ES: (
            "Pasa {amount} a «{goal}».",
            "Aparta {amount} para «{goal}».",
            "Un aporte de {amount} acerca «{goal}».",
        ),
        EN: (
            "Move {amount} to “{goal}”.",
            "Set aside {amount} for “{goal}”.",
            "A {amount} contribution brings “{goal}” closer.",
        ),
    },
    "play.treat": {
        ES: (
            "Te cabe un gusto de {amount}: los números dan.",
            "Vas bien: date un gusto de {amount}.",
            "Hay espacio para un gusto de {amount}.",
        ),
        EN: (
            "A {amount} treat fits: the numbers say so.",
            "You're doing well: treat yourself to {amount}.",
            "There's room for a {amount} treat.",
        ),
    },
}


def lang_of(language: str) -> str:
    """English when asked for it; Spanish otherwise (the product's home)."""
    return EN if language == EN else ES


def story_seed(user_id: UUID | str, period: str) -> str:
    return f"{user_id}|{period}"


def pick_variant(seed: str, key: str, count: int) -> int:
    """Stable across runs and processes (sha256), unlike the salted builtin `hash`."""
    digest = hashlib.sha256(f"{seed}#{key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % count


def render(key: str, lang: str, seed: str, **values: object) -> str:
    variants = TEMPLATES[key][lang]
    return variants[pick_variant(seed, key, len(variants))].format(**values)


def clip(name: str, limit: int = MAX_NAME_IN_TEXT) -> str:
    clean = " ".join(name.split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def capitalize(text: str) -> str:
    return text[:1].upper() + text[1:]


def money(amount: int, currency: str, lang: str) -> str:
    """`$653.700` in Spanish, `$653,700` in English; cents only when there are any."""
    exponent = minor_unit_exponent(currency) if is_supported_currency(currency) else 0
    value = Decimal(abs(amount)).scaleb(-exponent)
    whole = int(value)
    cents = int((value - whole).scaleb(exponent)) if exponent else 0
    thousands, decimal_mark = (".", ",") if lang == ES else (",", ".")
    digits = f"{whole:,}".replace(",", thousands)
    fraction = f"{decimal_mark}{cents:0{exponent}d}" if cents else ""
    symbol = "€" if currency == "EUR" else "$"
    sign = "-" if amount < 0 else ""
    return f"{sign}{symbol}{digits}{fraction}"


def percent(fraction: float, lang: str) -> str:
    """Absolute and whole: the sentence already says "more" or "less"."""
    value = round_half_up(abs(fraction) * 100)
    return f"{value}{NBSP}%" if lang == ES else f"{value}%"


def month_name(period: str, lang: str) -> str:
    return MONTHS[lang][int(period[5:7]) - 1]


def weekday_name(index: int, lang: str, *, plural: bool = False) -> str:
    return (WEEKDAYS_PLURAL if plural else WEEKDAYS)[lang][index]


def day_and_month(day: str, lang: str) -> str:
    """`19 de diciembre` / `December 19`."""
    parsed = date.fromisoformat(day)
    month = MONTHS[lang][parsed.month - 1]
    return f"{parsed.day} de {month}" if lang == ES else f"{month} {parsed.day}"


def join_names(names: Sequence[str], lang: str) -> str:
    if len(names) <= 1:
        return "".join(names)
    last = " y " if lang == ES else " and "
    return ", ".join(names[:-1]) + last + names[-1]


def days_phrase(days: int, lang: str) -> str:
    if lang == ES:
        return f"{days} día" if days == 1 else f"{days} días"
    return f"{days} day" if days == 1 else f"{days} days"


def label(key: str, lang: str) -> str:
    return LABELS[key][lang]


@dataclass(frozen=True)
class Voice:
    """Who is being told: the language, the stable seed and the currency."""

    lang: str
    seed: str
    currency: str

    def money(self, amount: int) -> str:
        return money(amount, self.currency, self.lang)

    def pct(self, fraction: float) -> str:
        return percent(fraction, self.lang)

    def say(self, key: str, **values: object) -> str:
        return render(key, self.lang, self.seed, **values)

    def month_words(self, period: str, prefix: str = "month") -> dict[str, str]:
        """`{month}` and `{Month}` for a period (English capitalizes both)."""
        name = month_name(period, self.lang)
        return {prefix: name, capitalize(prefix): capitalize(name)}

    def trait(self, key: str, **values: object) -> str:
        return TRAITS[key][self.lang].format(**values)


def play_text(
    voice: Voice, action: str, params: Mapping[str, object], reason: str | None = None
) -> str:
    """The play's own sentence. `reason` picks a variant family that explains WHY
    (`no_caps`, `small`) when the action has one; unknown reasons fall back."""
    key = f"play.{action}"
    if reason is not None and f"{key}.{reason}" in TEMPLATES:
        key = f"{key}.{reason}"

    def amount(name: str) -> str:
        value = params[name]
        return voice.money(value if isinstance(value, int) else 0)

    def name_of(field_name: str) -> str:
        return clip(str(params.get(field_name) or "?"))

    if action in ("set_category_cap", "raise_category_cap"):
        current = amount("current_target") if "current_target" in params else ""
        return voice.say(
            key, target=amount("target"), category=name_of("category_name"), current=current
        )
    if action == "set_month_cap":
        return voice.say(key, target=amount("target"))
    if action == "contribute_goal":
        return voice.say(key, amount=amount("amount"), goal=name_of("goal_name"))
    return voice.say(key, amount=amount("amount"))
