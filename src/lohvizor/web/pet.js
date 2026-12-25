/* Мамонт живёт сам: ест, спит, какает, танцует. Действие описано данными: что сказать, что нарисовать, чем двигать.
   by: предметы рядом (стоят на месте), worn: предметы на нём (двигаются вместе с ним), pose: замереть так, move: повторять. */
const MAX_PILES = 2, FULL = 3, TOILET = 45 * 60e3; // живот не копит впрок, а в туалет не чаще раза в 45 минут: иначе других дел не видно
const INK = "#15140c", FUR = "#6b3a1e", DARK = "#4a2612", RED = "#dd2c1a", WATER = "#2f7fd1", GRASS = "#3d8b37", COIN = "#f0a000", BONE = "#fff3d6";
const dot = (x, y, r, fill, line = "") => `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}"${line && ` stroke="${line}" stroke-width="2"`}/>`;
const shape = (d, fill) => `<path d="${d}" fill="${fill}"/>`;
const line = (d, color = INK, w = 3) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const fx = (name, ms, wait, what) => `<g class="fx" data-f="${name}" data-ms="${ms}" data-wait="${wait}">${what}</g>`;
const coin = (x, y, r = 8) => dot(x, y, r, COIN, INK) + line(`M${x} ${y - r / 2}v${r}`, INK, 2);
const note = (x, y) => dot(x, y, 4, INK) + line(`M${x + 3} ${y}v-15l8 3`, INK, 2.5);
const zed = (x, y, s) => line(`M${x} ${y}h${s}l-${s} ${s}h${s}`, INK, 3);
const heart = (x, y) => shape(`M${x} ${y + 9}c-14-9-8-18 0-12 8-6 14 3 0 12z`, RED);
const pile = (x, y) => shape(`M${x - 13} ${y}q-5-9 4-10 -2-8 6-8 0-7 7-9 0 6 3 9 7 1 4 8 9 2 4 10z`, DARK) + line(`M${x - 6} ${y - 9}q6 3 12 0`, "#8a5a38", 2);
const drop = (x, y, color = WATER) => shape(`M${x} ${y}q7 9 0 13 -7-4 0-13z`, color);
const cloud = (x, y, color) => dot(x, y, 8, color) + dot(x - 9, y + 3, 6, color) + dot(x + 9, y + 3, 6, color);

/* как двигаются предметы */
const FX = {
  rise: [{ transform: "translate(0,8px) scale(.4)", opacity: 0 }, { opacity: 1, offset: .3 }, { transform: "translate(10px,-30px) scale(1.1)", opacity: 0 }],
  fall: [{ transform: "translateY(-150px)" }, { transform: "translateY(4px)", offset: .9 }, { transform: "translateY(4px)", opacity: 0 }],
  puff: [{ transform: "scale(.3)", opacity: 0 }, { opacity: .9, offset: .3 }, { transform: "translateX(-26px) scale(1.8)", opacity: 0 }],
  spray: [{ transform: "translate(-6px,-10px)", opacity: 0 }, { opacity: 1, offset: .2 }, { transform: "translate(16px,64px)", opacity: 0 }],
  shoot: [{ transform: "none", opacity: 1 }, { transform: "translate(46px,-8px) scale(1.4)", opacity: 0 }],
  spin: [{ transform: "none" }, { transform: "rotate(360deg)" }],
  bob: [{ transform: "translateY(0)" }, { transform: "translateY(-9px)" }, { transform: "translateY(0)" }],
  bounce: [{ transform: "translateY(0) scale(1.1,.9)" }, { transform: "translateY(-62px)", easing: "ease-in" }, { transform: "translateY(0) scale(1.1,.9)" }],
  flit: [{ transform: "translate(0,0)" }, { transform: "translate(-40px,-22px)" }, { transform: "translate(-90px,6px)" }, { transform: "translate(-50px,-14px)" }, { transform: "translate(0,0)" }],
  flap: [{ transform: "scaleX(1)" }, { transform: "scaleX(.25)" }, { transform: "scaleX(1)" }],
  dash: [{ transform: "translateX(40px)" }, { transform: "translateX(-250px)" }],
  gone: [{ transform: "scale(1)" }, { transform: "scale(.7)", offset: .35 }, { transform: "scale(.35)", offset: .7 }, { transform: "scale(0)" }],
  grow: [{ transform: "scale(.2)" }, { transform: "scale(1.5)", offset: .85 }, { transform: "scale(2)", opacity: 0 }],
  blink: [{ opacity: 0 }, { opacity: 0, offset: .7 }, { opacity: 1, offset: .75 }, { opacity: 0 }],
  shake: [{ transform: "rotate(-7deg)" }, { transform: "rotate(7deg)" }, { transform: "rotate(-7deg)" }],
  juggle: [{ transform: "translate(0,0)" }, { transform: "translate(-14px,-70px)" }, { transform: "translate(-34px,0)" }, { transform: "translate(0,0)" }],
  lift: [{ transform: "translateY(0)" }, { transform: "translateY(-74px)", offset: .4 }, { transform: "translateY(-74px)", offset: .7 }, { transform: "translateY(0)" }],
  pull: [{ transform: "translateY(26px)", opacity: 0 }, { transform: "translateY(26px)", opacity: 0, offset: .6 }, { opacity: 1, transform: "translateY(0)", offset: .8 }, { opacity: 1, transform: "translateY(0)" }],
};
const snow = [10, 45, 78, 112, 150, 184].map((x, i) => fx("fall", 2300 + i * 170, i * 330, dot(x, 136, 4, "#fff"))).join("");
const rain = [6, 40, 74, 108, 142, 176].map((x, i) => fx("fall", 800 + i * 60, i * 130, drop(x, 126))).join("");
const party = [[20, RED], [52, WATER], [86, GRASS], [120, "#fff"], [154, RED], [188, WATER]].map(([x, c], i) => fx("fall", 1700 + i * 130, i * 210, shape(`M${x} 128h9v6h-9z`, c))).join("");
const zzz = fx("rise", 2600, 0, zed(168, 40, 9)) + fx("rise", 2600, 900, zed(180, 26, 12)) + fx("rise", 2600, 1800, zed(192, 8, 15));
const notes = fx("rise", 1500, 0, note(176, 40)) + fx("rise", 1500, 500, note(192, 58)) + fx("rise", 1500, 1000, note(160, 24));
const shades = shape("M129 50h32v5h8v12q-9 8-15 0v-5h-5v5q-9 9-17 0z", INK);

const LIE = [["body", "translateY(13%)"], ["legs", "scaleY(.56)"], ["trunk", "rotate(-62deg)"]], SQUAT = [["body", "translateY(9%)"], ["legs", "scaleY(.68)"]];
const CHEW = ["trunk", ["rotate(-10deg)", "rotate(22deg) scaleY(.5)", "rotate(-10deg)"], 900], MARCH = [["legsA", ["rotate(17deg)", "rotate(-17deg)", "rotate(17deg)"], 640], ["legsB", ["rotate(-17deg)", "rotate(17deg)", "rotate(-17deg)"], 640]];
const ROCK = ["body", ["rotate(-5deg)", "rotate(5deg)", "rotate(-5deg)"], 700], JUMP = ["body", ["translateY(0)", "translateY(-13%)", "translateY(0)"], 620], UP = [["trunk", "rotate(-105deg)"]];
const there = (left, ms) => ["me", [{ transform: "none" }, { transform: "scaleX(-1)", offset: .02 }, { transform: `translateX(${left}px) scaleX(-1)`, offset: .48 }, { transform: `translateX(${left}px)`, offset: .52 }, { transform: "none" }], ms];

const ACTS = {
  sleep: { kind: "rest", s: 22, say: ["Сплю. Цены, ведите себя прилично", "Хр-р-р. Снятся скидки"], bare: 1, shut: 1, by: zzz, pose: LIE, move: [["body", ["translateY(13%)", "translateY(13%) scaleY(1.04)", "translateY(13%)"], 2800]], give: { rest: 55 } },
  nap: { kind: "rest", s: 10, say: ["Вздремну стоя. Пять минуточек"], shut: 1, by: zzz, move: [["body", ["none", "rotate(3deg)", "none"], 3000]], give: { rest: 20 } },
  yawn: { kind: "rest", s: 4, say: ["Уа-а-а. Долго ты выбираешь"], shut: 1, by: dot(163, 92, 8, "#7c1610"), pose: [["trunk", "rotate(-70deg)"]], move: [["body", ["none", "rotate(-4deg)", "none"], 2000]], give: { rest: 4 } },
  tan: { kind: "rest", s: 9, say: ["Загораю. Вкладка вместо пляжа"], bare: 1, worn: shades, by: fx("spin", 9000, 0, dot(190, 12, 11, RED) + line("M190-8v5M190 27v5M170 12h5M205 12h5M176-2l3 3M201 23l3 3M204-2l-3 3M179 23l-3 3", RED, 3)), pose: LIE, give: { rest: 15, joy: 8 } },
  meditate: { kind: "rest", s: 8, say: ["Ом-м-м. Отпускаю переплату"], shut: 1, bare: 1, by: shape("M40 138h110v4h-110z", INK), move: [["body", ["translateY(-6%)", "translateY(-15%)", "translateY(-6%)"], 2600]], pose: [["legs", "scaleY(.4)"]], give: { rest: 12, joy: 5 } },
  grass: { kind: "eat", s: 7, say: ["Жую траву. Бесплатно и без доставки", "Хрум-хрум. Местная, самовывоз"], bare: 1, by: fx("gone", 7000, 0, line("M156 140q-3-14-9-18M163 140v-24M170 140q3-14 9-18M176 140q5-8 10-10", GRASS, 4)), move: [CHEW], give: { food: 25, belly: 1 } },
  tag: { kind: "eat", s: 6, say: ["Съел ценник. Теперь даром", "Ценник вкусный, а цена нет"], bare: 1, by: fx("gone", 6000, 0, shape("M154 108h20l7 8v25h-34v-25z", RED) + dot(164, 115, 3, INK) + shape("M152 123h24v10h-24z", "#fff")), move: [CHEW], give: { food: 15, belly: 1 } },
  melon: { kind: "eat", s: 7, say: ["Арбуз! Не с рук, а с огорода"], bare: 1, by: fx("gone", 7000, 0, shape("M144 116h48q-2 24-24 25-22-1-24-25z", GRASS) + shape("M149 116h38q-2 18-19 19-17-1-19-19z", RED) + dot(161, 122, 1.8, INK) + dot(169, 126, 1.8, INK) + dot(176, 121, 1.8, INK)), move: [CHEW], give: { food: 30, belly: 1 } },
  cake: { kind: "eat", s: 7, say: ["Тортик. У меня день рождения каждый четверг"], bare: 1, by: fx("gone", 7000, 600, shape("M146 120h44v21h-44z", "#fff") + shape("M146 120h44v7q-5 5-11 0-5 5-11 0-5 5-11 0-6 5-11 0z", RED) + line("M168 119v-10", INK, 3) + dot(168, 105, 3, RED)), worn: shape("M112 10l14-30 16 27z", WATER) + dot(126, -20, 4, RED), move: [CHEW], give: { food: 25, joy: 10, belly: 1 } },
  noodles: { kind: "eat", s: 7, say: ["Лапша. С ушей снял, продавец навешал"], bare: 1, by: shape("M146 122h46q-3 19-14 19h-18q-11 0-14-19z", RED) + fx("bob", 900, 0, line("M156 121q4-12 0-22M165 121q-4-12 0-24M174 121q4-12 0-22M182 121q-3-10 0-18", BONE, 3.5)), move: [CHEW], give: { food: 30, belly: 1 } },
  drink: { kind: "eat", s: 6, say: ["Пью из ведра. Ведро б/у, торг уместен"], bare: 1, by: shape("M146 118h38l-5 23h-28z", "#8b8f94") + shape("M149 118h32v4h-32z", WATER), move: [["trunk", ["rotate(-4deg)", "rotate(-4deg) scaleY(.93)", "rotate(-4deg)"], 700]], give: { food: 8, belly: 1 } },
  coffee: { kind: "eat", s: 6, say: ["Кофе. Без него я сразу беру первое попавшееся"], bare: 1, by: shape("M152 118h26v23h-26z", "#fff") + line("M179 123q10 0 8 8t-9 5", "#fff", 4) + fx("rise", 1700, 0, line("M160 112q-4-6 0-11", INK, 2.5)) + fx("rise", 1700, 800, line("M170 112q4-6 0-11", INK, 2.5)), move: [CHEW], give: { rest: 14 } },
  poop: { kind: "need", s: 6, say: ["Не смотри. Я сейчас", "Минутку. Выкладываю своё объявление"], bare: 1, pose: SQUAT, move: [["tail", ["rotate(40deg)", "rotate(52deg)", "rotate(40deg)"], 300], ["body", ["translateY(9%)", "translateY(10.5%)", "translateY(9%)"], 340]], by: fx("pull", 6000, 0, pile(14, 140)), done: () => { life.piles++; piles(); say("Отдам даром. Самовывоз, нажми на кучу"); return true; }, give: { belly: -9, joy: 6 } },
  toot: { kind: "need", s: 4, say: ["Это не я. Это продавец рядом", "Пук. Состояние как новое"], by: fx("puff", 1300, 0, cloud(4, 92, "#7da33a")) + fx("puff", 1300, 450, cloud(2, 104, "#7da33a")), move: [["tail", ["rotate(20deg)", "rotate(60deg)", "rotate(20deg)"], 260], ["body", ["none", "rotate(3deg)", "none"], 520]], give: { joy: 4 } },
  burp: { kind: "need", s: 3, say: ["Бэ-э. Ценник не переварился"], by: fx("shoot", 900, 0, cloud(198, 100, "#fff")), pose: [["trunk", "rotate(-80deg)"]], move: [["body", ["none", "rotate(-4deg)", "none"], 900]] },
  hiccup: { kind: "need", s: 5, say: ["Ик. Кто-то вспомнил мою предоплату"], move: [["body", [{ transform: "none" }, { transform: "translateY(-7%)", offset: .1 }, { transform: "none", offset: .2 }, { transform: "none" }], 1200]] },
  sneeze: { kind: "need", s: 4, say: ["Ап-чхи! Пыльное объявление, с марта висит"], shut: 1, by: fx("shoot", 1000, 300, drop(190, 80) + drop(198, 92) + drop(186, 98)), pose: [["trunk", "rotate(-75deg)"]], move: [["body", ["rotate(-8deg)", "rotate(6deg)", "rotate(-8deg)"], 1000]] },
  scratch: { kind: "need", s: 5, say: ["Чешусь. Блохи тоже б/у"], pose: [["body", "rotate(-7deg)"]], move: [["hind", ["rotate(-50deg)", "rotate(-78deg)", "rotate(-50deg)"], 190]], give: { joy: 5 } },
  shake: { kind: "need", s: 3, say: ["Отряхиваюсь. Полцены осыпалось"], by: fx("shoot", 800, 0, shape("M176 30l9-3-5 7z", FUR)) + fx("shoot", 800, 260, shape("M172 60l9-3-5 7z", FUR)) + fx("puff", 800, 130, shape("M14 46l9-3-5 7z", FUR)), move: [["body", ["rotate(-4deg)", "rotate(4deg)", "rotate(-4deg)"], 130]], give: { joy: 3 } },
  shower: { kind: "wash", s: 7, say: ["Моюсь. Чистый мамонт дороже на 12 %"], shut: 1, by: [70, 92, 114, 136].map((x, i) => fx("spray", 900, i * 200, drop(x, 6))).join("") + shape("M30 139q70-7 130 0v3h-130z", WATER), pose: [["trunk", "rotate(-192deg)"]], move: [ROCK], give: { joy: 14 } },
  brush: { kind: "wash", s: 6, say: ["Чищу бивень. Товарный вид, сам понимаешь"], bare: 1, by: fx("shake", 260, 0, line("M168 112l34-22", WATER, 5) + shape("M160 104l14-9 6 9-14 9z", "#fff")) + fx("rise", 1300, 0, dot(172, 96, 5, "#fff")) + fx("rise", 1300, 600, dot(182, 100, 4, "#fff")), pose: [["trunk", "rotate(-30deg)"]], give: { joy: 6 } },
  dance: { kind: "play", s: 8, say: ["Танцую. Сэкономил, имею право", "Тыц-тыц. Скидка дня"], by: notes, move: [ROCK, ...MARCH, ["trunk", ["rotate(-20deg)", "rotate(-70deg)", "rotate(-20deg)"], 700]], give: { joy: 16, rest: -6 } },
  moonwalk: { kind: "play", s: 7, say: ["Лунная походка. Ухожу от плохой сделки красиво"], worn: shape("M108 12h50v6h-50zM116-8h33v21h-33z", INK), move: [["me", ["none", "translateX(-130px)", "none"], 7000], ...MARCH], give: { joy: 14, rest: -5 } },
  stroll: { kind: "play", s: 9, say: ["Гуляю. Приценяюсь", "Обхожу свои владения"], move: [there(-150, 9000), ...MARCH], give: { joy: 6, rest: -3 } },
  skate: { kind: "play", s: 7, say: ["Качусь, как цены вниз"], worn: shape("M28 140h112v5h-112z", RED) + dot(46, 149, 5, INK) + dot(122, 149, 5, INK), move: [there(-170, 7000)], pose: [["body", "translateY(-6%)"]], give: { joy: 16, rest: -5 } },
  jump: { kind: "play", s: 5, say: ["Прыг! До верхней цены не достал"], move: [JUMP], give: { joy: 10, rest: -6 } },
  rope: { kind: "play", s: 7, say: ["Скакалка. Держу форму ледникового периода"], bare: 1, by: `<g class="fx" data-f="spin" data-ms="620" data-wait="0"><path d="M10 74C10 190 196 190 196 74" fill="none" stroke="${RED}" stroke-width="4"/><path d="M10 74C10 -42 196 -42 196 74" fill="none"/></g>`, move: [JUMP], give: { joy: 12, rest: -8 } },
  somersault: { kind: "play", s: 4, say: ["Сальто! Дома не повторять"], bare: 1, move: [["body", ["none", "translateY(-14%) rotate(180deg)", "none rotate(360deg)"].map((t) => t.replace("none ", "")), 1600, 2]], give: { joy: 12, rest: -8 }, mid: 1 },
  headstand: { kind: "play", s: 6, say: ["Стою на голове. Так цены растут вниз"], bare: 1, mid: 1, pose: [["body", "rotate(180deg)"]], move: [["legsA", ["rotate(-20deg)", "rotate(20deg)", "rotate(-20deg)"], 800], ["legsB", ["rotate(20deg)", "rotate(-20deg)", "rotate(20deg)"], 800]], give: { joy: 12, rest: -5 } },
  ball: { kind: "play", s: 7, say: ["Чеканю мяч. Рекорд: два"], bare: 1, by: fx("bounce", 900, 0, dot(182, 128, 12, "#fff", INK) + shape("M182 121l6 5-2 7h-8l-2-7z", INK)), move: [["trunk", ["rotate(-20deg)", "rotate(-50deg)", "rotate(-20deg)"], 900], ["ear", ["none", "rotate(12deg)", "none"], 450]], give: { joy: 18, rest: -6 } },
  juggle: { kind: "play", s: 7, say: ["Жонглирую чужими деньгами. Как посредник"], bare: 1, by: [0, 330, 660].map((w) => fx("juggle", 990, w, coin(224, 92))).join(""), pose: [["trunk", "rotate(-60deg)"]], give: { joy: 14 } },
  butterfly: { kind: "play", s: 8, say: ["Бабочка! Дешевле сегодня не видел"], by: fx("flit", 4000, 0, fx("flap", 260, 0, shape("M184 20c-16-14-20 8-1 5-15 6-4 18 2 1 6 17 17 5 1-1 19 3 15-19-2-5z", RED)) + line("M184 18v14", INK, 2.5)), move: [["body", ["none", "rotate(-6deg)", "none", "rotate(4deg)", "none"], 4000], ["trunk", ["rotate(-40deg)", "rotate(-90deg)", "rotate(-40deg)"], 2000]], give: { joy: 14 } },
  bubbles: { kind: "play", s: 7, say: ["Пузырь. Как цены перед праздниками"], bare: 1, by: fx("grow", 2300, 0, dot(180, 92, 13, "#f58ab0", INK)), pose: [["trunk", "rotate(35deg) scaleY(.6)"]], give: { joy: 9 } },
  balloon: { kind: "play", s: 8, say: ["Улетаю. Пишите в личку"], bare: 1, worn: line("M80 42q6-16 0-30", INK, 2) + shape("M80 13c-30-20-22-52 0-52s30 32 0 52z", RED), move: [["body", ["none", "translateY(-20%) rotate(-3deg)", "translateY(-16%) rotate(3deg)", "none"], 8000], ["legs", ["rotate(-8deg)", "rotate(8deg)", "rotate(-8deg)"], 700]], give: { joy: 16 } },
  hide: { kind: "play", s: 7, say: ["Меня нет. Объявление снято с публикации"], clip: 1, move: [["body", [{ transform: "none" }, { transform: "translateY(105%)", offset: .12 }, { transform: "translateY(105%)", offset: .5 }, { transform: "translateY(62%)", offset: .58 }, { transform: "translateY(62%)", offset: .82 }, { transform: "none" }], 7000]], give: { joy: 12 } },
  trumpet: { kind: "play", s: 5, say: ["Ту-ду-у! Дешёвое привезли"], by: notes, pose: UP, move: [["body", ["none", "rotate(-5deg)", "none"], 900]], give: { joy: 9 } },
  guitar: { kind: "play", s: 8, say: ["Песня про мамонтёнка. Плачут даже перекупы"], bare: 1, by: notes, worn: shape("M78 92c-20-10-30 24-10 26 14 2 14-8 26-10 16-4 8-24-16-16z", "#c0601c") + line("M92 98l58-26", INK, 6) + dot(76, 105, 5, INK), move: [ROCK, ["front", ["rotate(-14deg)", "rotate(4deg)", "rotate(-14deg)"], 260]], give: { joy: 15 } },
  gym: { kind: "play", s: 7, say: ["Качаюсь. Держать цену тяжело"], bare: 1, by: fx("lift", 2300, 0, line("M184 134h48", INK, 5) + shape("M180 120h10v28h-10zM226 120h10v28h-10z", RED)), move: [["trunk", ["rotate(-20deg)", "rotate(-95deg)", "rotate(-95deg)", "rotate(-20deg)"], 2300]], give: { joy: 8, rest: -10 } },
  dig: { kind: "work", s: 7, say: ["Рою. Где-то тут была нормальная цена"], bare: 1, by: shape("M140 141q28-16 58 0z", DARK) + fx("pull", 7000, 0, coin(170, 122, 10)) + fx("spray", 600, 0, dot(186, 118, 3, DARK)), move: [["front", ["rotate(-34deg)", "rotate(10deg)", "rotate(-34deg)"], 320], ["body", ["rotate(4deg)", "rotate(6deg)", "rotate(4deg)"], 320]], give: { joy: 10, rest: -5 } },
  search: { kind: "work", s: 7, say: ["Ищу подвох мелким шрифтом", "Так, а где тут скол?"], bare: 1, by: fx("flit", 5000, 0, dot(180, 118, 14, "#ffffffb0", INK) + line("M190 128l12 13", INK, 6)), pose: [["trunk", "rotate(-24deg)"]], move: [["body", ["rotate(4deg)", "rotate(7deg)", "rotate(4deg)"], 2500]], give: { joy: 4 } },
  money: { kind: "work", s: 7, say: ["Считаю сдачу. Опять не хватает"], bare: 1, by: coin(158, 134) + coin(158, 128) + coin(178, 134) + coin(178, 128) + coin(178, 122) + fx("bob", 600, 0, coin(158, 118)), move: [["trunk", ["rotate(-8deg)", "rotate(8deg) scaleY(.8)", "rotate(-8deg)"], 600]], give: { joy: 7 } },
  news: { kind: "work", s: 8, say: ["Пишут, что подорожало всё. Кроме мамонтов"], bare: 1, by: fx("shake", 3000, 0, shape("M150 84h52v44h-52z", "#fff") + line("M156 92h40", INK, 5) + line("M156 102h16M156 109h16M156 116h16M180 102h16M180 109h16M180 116h16", "#777", 2)), pose: [["trunk", "rotate(-28deg)"]], give: { joy: 4 } },
  phone: { kind: "work", s: 8, say: ["Служба безопасности банка? А я мамонт", "Алло. Нет, код из СМС не скажу"], bare: 1, by: fx("shake", 280, 0, shape("M200 72h20v36h-20z", INK) + shape("M203 76h14v25h-14z", "#9fd4ff")), pose: [["trunk", "rotate(-60deg)"]], move: [["ear", ["none", "rotate(16deg)", "none"], 500]], give: { joy: 5 } },
  selfie: { kind: "work", s: 5, say: ["Селфи. На фото как новый"], bare: 1, by: shape("M216 40h17v28h-17z", INK) + dot(224, 47, 3, WATER) + fx("blink", 1600, 0, shape("M224 16l4 13 13-5-6 12 14 7h-47l12-7-7-12 13 5z", "#fff")), pose: [["trunk", "rotate(-92deg)"]], give: { joy: 8 } },
  laptop: { kind: "work", s: 8, say: ["Пишу продавцу: «Ещё актуально?»"], bare: 1, by: shape("M160 106h38v26h-38z", INK) + shape("M163 109h32v20h-32z", "#9fd4ff") + shape("M148 133h54v7h-54z", "#8b8f94"), move: [["trunk", ["rotate(2deg)", "rotate(8deg) scaleY(.93)", "rotate(2deg)"], 240]], give: { joy: 3 } },
  fishing: { kind: "work", s: 9, say: ["Рыбачу. Клюнул башмак, 43-й размер"], bare: 1, by: line("M206 108L236 44V96", INK, 2.5) + fx("pull", 9000, 0, shape("M230 96h12v18h12v9h-24z", DARK)), pose: [["trunk", "rotate(-50deg)"]], give: { joy: 9 } },
  repair: { kind: "work", s: 7, say: ["Чиню. После меня «на запчасти»"], bare: 1, by: shape("M152 122h42v19h-42z", "#8b8f94") + fx("shake", 300, 0, line("M182 116l10-26", "#a05a20", 5) + shape("M182 82l20 7-4 10-20-7z", INK)) + fx("rise", 600, 0, dot(172, 116, 2.5, RED)), move: [["trunk", ["rotate(-30deg)", "rotate(-48deg)", "rotate(-30deg)"], 300]], give: { joy: 5 } },
  shades: { kind: "mood", s: 6, say: ["Крутой. Предоплату не вношу"], worn: shades, pose: [["trunk", "rotate(-14deg)"]], move: [["body", ["none", "rotate(-3deg)", "none"], 1800]], give: { joy: 8 } },
  spy: { kind: "mood", s: 7, say: ["Я не мамонт, я обычный покупатель"], worn: dot(145, 58, 13, "none", INK) + dot(168, 58, 9, "none", INK) + line("M158 58h2M132 55l-16-4", INK, 3) + shape("M150 78q12-10 24 0 10-4 12 3-10 7-24 2-14 5-24-2 2-7 12-3z", INK), move: [there(-90, 7000), ...MARCH], give: { joy: 9 } },
  snow: { kind: "mood", s: 8, say: ["Снег! Наконец-то нормальная погода"], by: snow, worn: shape("M106 14q22-26 48 2l-3 6q-22-10-42 0z", RED) + dot(128, -6, 6, "#fff"), move: [["body", ["none", "rotate(1.5deg)", "rotate(-1.5deg)", "none"], 160]], give: { joy: 10 } },
  rain: { kind: "mood", s: 8, say: ["Дождь. А вот зонт за полцены"], bare: 1, by: rain, worn: line("M128 14v-20", INK, 4) + shape("M62 2q66-56 132 0-11-7-22 0-11-7-22 0-11-7-22 0-11-7-22 0-11-7-22 0-11-7-22 0z", RED), give: { joy: 2 } },
  cry: { kind: "mood", s: 6, say: ["Прадедушка внёс предоплату. До сих пор ждёт"], shut: 1, by: fx("spray", 1100, 0, drop(150, 72)) + fx("spray", 1100, 500, drop(140, 74)) + shape("M136 139q20-5 44 0v3h-44z", WATER), move: [["body", ["none", "translateY(1.5%)", "none"], 500]], give: { joy: -4 } },
  mouse: { kind: "mood", s: 5, say: ["Мышь! Нет, компьютерная. Нет, живая!"], by: fx("dash", 2500, 0, shape("M196 140q2-14 18-13 12 1 13 13z", "#8b8f94") + dot(202, 129, 4, "#8b8f94") + dot(202, 135, 1.6, INK) + line("M227 138q12 0 14-8", "#8b8f94", 2.5)), move: [["body", ["none", "translateY(-15%)", "none"], 420], ["trunk", ["rotate(-80deg)", "rotate(-115deg)", "rotate(-80deg)"], 300]], give: { joy: -3 } },
  love: { kind: "mood", s: 5, say: ["Люблю тебя. И скидки. Скидки сильнее"], by: fx("rise", 1600, 0, heart(172, 34)) + fx("rise", 1600, 500, heart(188, 52)) + fx("rise", 1600, 1000, heart(156, 18)), move: [ROCK], give: { joy: 12 } },
  party: { kind: "mood", s: 6, say: ["Праздник! Никто сегодня не развёл"], by: party, worn: shape("M112 10l14-30 16 27z", WATER) + dot(126, -20, 4, RED), pose: UP, move: [JUMP], give: { joy: 16 } },
  wave: { kind: "mood", s: 4, say: ["Привет! Чего сегодня не купим?"], move: [["trunk", ["rotate(-75deg)", "rotate(-125deg)", "rotate(-75deg)"], 700]], give: { joy: 5 } },
  think: { kind: "mood", s: 6, say: ["Думаю. Брать или не брать?"], by: dot(176, 36, 4, "#fff") + dot(184, 24, 6, "#fff") + fx("bob", 1600, 0, dot(200, 2, 17, "#fff") + line("M195-4q1-8 8-5t-2 9v3M201 9v.5", INK, 3)), pose: [["trunk", "rotate(30deg) scaleY(.55)"]], give: { joy: 2 } },
  ghost: { kind: "mood", s: 6, say: ["Призрак старой цены. Бу!"], by: fx("flit", 6000, 0, shape("M176 62V38q0-17 14-17t14 17v24l-5-5-4 5-5-5-5 5-4-5z", "#fff") + dot(185, 37, 2.6, INK) + dot(195, 37, 2.6, INK)), move: [["body", ["rotate(-2deg)", "rotate(2deg)", "rotate(-2deg)"], 110]], give: { joy: -2 } },
};

/* просит на еду: это про чаевые автору, поэтому только пока есть страница для них */
const BOWL = shape("M144 122h48q-3 19-15 19h-18q-12 0-15-19z", RED) + line("M142 122h52", INK, 3), DREAM = dot(178, 34, 4, "#fff") + dot(187, 22, 6, "#fff") + dot(206, -2, 19, "#fff");
Object.assign(ACTS, {
  beg: { kind: "beg", s: 11, say: ["Жрать хочу. Скинь на травку", "Миска пустая. Намёк понятен?"], bare: 1, by: BOWL + DREAM + fx("bob", 1400, 0, coin(206, -2, 11)), pose: SQUAT, move: [["trunk", ["rotate(-10deg)", "rotate(-45deg)", "rotate(-10deg)"], 1100]] },
  starve: { kind: "beg", s: 11, say: ["Падаю от голода. Спасёт монетка", "Ищу цены на голодный желудок"], bare: 1, shut: 1, by: BOWL + fx("fall", 2600, 0, coin(168, 116)), pose: LIE, move: [["tail", ["none", "rotate(16deg)", "none"], 900]] },
  knock: { kind: "beg", s: 9, say: ["Стучу миской. Мамонт не кормлен!", "Программа бесплатная, а трава нет"], bare: 1, by: fx("shake", 260, 0, BOWL), move: [["trunk", ["rotate(-8deg)", "rotate(10deg)", "rotate(-8deg)"], 260], ROCK] },
});

/* ---------- жизнь ---------- */
const beast = $("#mammoth"), BODY = beast.querySelector("svg"), CALM = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const PARTS = { me: [beast], body: [BODY], trunk: [...BODY.querySelectorAll(".trunk")], tail: [...BODY.querySelectorAll(".tail")], ear: [...BODY.querySelectorAll(".ear")],
  legs: [...BODY.querySelectorAll(".leg")], legsA: [...BODY.querySelectorAll(".leg.a")], legsB: [...BODY.querySelectorAll(".leg.b")],
  hind: [BODY.querySelectorAll(".leg.a")[1]], front: [BODY.querySelectorAll(".leg.b")[1]] };
const life = { food: 70, rest: 80, joy: 70, belly: 0, piles: 0, cleaned: 0, born: Date.now(), at: Date.now(), tipped: 0, pooped: Date.now() };
try { Object.entries(JSON.parse(localStorage.getItem("mammoth")) || {}).forEach(([k, v]) => { if (k in life && Number.isFinite(v)) life[k] = v; }); } catch { /* запись испорчена: начинаем заново */ }
const level = (v) => Math.max(0, Math.min(100, v));
function age() { // пока программа закрыта, он тоже живёт: голодает и скучает, но отсыпается
  const hours = Math.max(0, Date.now() - life.at) / 36e5;
  life.food = level(life.food - hours * 7); life.joy = level(life.joy - hours * 5); life.rest = level(life.rest + (hours > 1 ? hours * 9 : -hours * 5));
  life.belly = Math.min(FULL, life.belly);
  life.piles = Math.max(0, Math.min(MAX_PILES, Math.floor(life.piles))); life.at = Date.now();
}
function save() { try { localStorage.setItem("mammoth", JSON.stringify(life)); } catch { /* память закрыта: живёт до перезагрузки */ } }

let act = null, running = [], actTimer = 0, nextTimer = 0, bag = [], pokes = 0, lastPoke = 0, menuTimer = 0, sinceBeg = 4;
const any = (list) => list[Math.floor(Math.random() * list.length)];
function say(text, loud) { const p = $("#joke"); p.setAttribute("aria-live", loud ? "polite" : "off"); p.textContent = text; }
function run(nodes, frames, opts) {
  if (CALM) return;
  nodes.forEach((n) => { if (n?.animate) running.push(n.animate(frames.map((f) => typeof f === "string" ? { transform: f } : f), { easing: "ease-in-out", ...opts })); });
}
function halt() { // бросить дело сразу
  clearTimeout(actTimer); running.forEach((a) => a.cancel()); running = []; act = null;
  beast.classList.remove("shut", "bare", "clip", "mid");
  beast.querySelectorAll(".worn, .stuff").forEach((n) => n.remove());
}
const SVG = "http://www.w3.org/2000/svg";
function put(parent, tag, cls, html) { const n = document.createElementNS(SVG, tag); n.setAttribute("class", cls); n.innerHTML = html; parent.append(n); return n; }
function play(name, loud) {
  const a = ACTS[name]; halt(); act = name;
  if (a.by) { const box = put(beast, "svg", "stuff", a.by); box.setAttribute("viewBox", BODY.getAttribute("viewBox")); box.setAttribute("aria-hidden", "true"); }
  if (a.worn) put(BODY, "g", "worn", a.worn);
  ["shut", "bare", "clip", "mid"].forEach((c) => beast.classList.toggle(c, !!a[c]));
  beast.querySelectorAll(".fx").forEach((g) => run([g], FX[g.dataset.f], { duration: +g.dataset.ms, delay: +g.dataset.wait, iterations: Infinity, easing: "linear", fill: "backwards" }));
  (a.pose || []).forEach(([part, to]) => run(PARTS[part], ["none", to], { duration: 450, fill: "forwards" }));
  (a.move || []).forEach(([part, frames, ms, times]) => run(PARTS[part], frames, { duration: ms, iterations: times || Infinity, delay: a.pose ? 450 : 0 }));
  say(any(a.say), loud);
  actTimer = setTimeout(() => finish(a), a.s * 1000);
}
function finish(a) {
  for (const k in a.give) life[k] = k === "belly" ? Math.max(0, Math.min(FULL, life.belly + a.give[k])) : level(life[k] + a.give[k]);
  halt(); const said = a.done?.(); if (!said) say("");
  save(); meters(); plan(said ? 7000 : 0);
}
function choose() { // сначала нужда, потом настроение: каждое дело из мешка по разу, чтобы не повторяться
  const kind = (k) => any(Object.keys(ACTS).filter((n) => ACTS[n].kind === k)), hour = new Date().getHours(), night = hour >= 23 || hour < 6;
  if (TIPS && ++sinceBeg >= BEG_EVERY && Date.now() - life.tipped > FED_FOR) { sinceBeg = 0; return kind("beg"); }
  if (life.belly >= 2 && life.piles < MAX_PILES && Date.now() - life.pooped > TOILET) { life.pooped = Date.now(); return "poop"; }
  if (life.food < 25 && Math.random() < .6) return kind("eat");
  if ((life.rest < 20 || night) && Math.random() < .5) return "sleep";
  if (!bag.length) bag = Object.keys(ACTS).filter((n) => n !== "poop" && ACTS[n].kind !== "beg").sort(() => Math.random() - .5);
  return bag.pop();
}
const away = () => document.hidden || !$("#view-home").classList.contains("active") || $("#home-status").classList.contains("busy") || beast.getBoundingClientRect().bottom < 0;
function plan(wait = 0) {
  clearTimeout(nextTimer); if (CALM) return;
  nextTimer = setTimeout(() => {
    if (act) return;
    if (away()) return plan();
    age();
    if (life.piles >= MAX_PILES && Math.random() < .3) { say("Убери за мной, пройти негде"); return plan(); }
    play(choose());
  }, wait + 4000 + Math.random() * 6000);
}

/* кучи лежат, пока не уберёшь */
function piles() {
  const row = beast.parentNode; row.querySelectorAll(".pile").forEach((n) => n.remove());
  for (let i = 0; i < life.piles; i++) {
    const b = el("button", "pile"); b.type = "button"; b.style.setProperty("--i", i); b.setAttribute("aria-label", "Убрать кучу"); b.title = "Убрать кучу";
    const pic = put(b, "svg", "", pile(16, 30)); pic.setAttribute("viewBox", "0 0 32 32");
    pic.setAttribute("preserveAspectRatio", "xMidYMax meet"); // под палец кнопка выше рисунка: без этого куча висит в воздухе
    b.onclick = () => { life.piles--; life.cleaned++; life.joy = level(life.joy + 6); piles(); save(); meters(); if (!act) say(any(["Спасибо. Барыга бы и это продал", "Чисто. Теперь можно снова"]), true); };
    row.append(b);
  }
}

/* уход: кнопки появляются после щелчка по мамонту, полоска показывает, сколько осталось */
const CARE = [["Покормить", "eat", "food"], ["Поиграть", "play", "joy"], ["Уложить", "rest", "rest"], ["Помыть", "wash", ""]];
const menu = $("#pet-menu");
CARE.forEach(([label, kind, need]) => {
  const b = el("button", need ? "need" : "", label); b.type = "button"; if (need) b.dataset.need = need;
  b.onclick = () => { openMenu(); clearTimeout(nextTimer); play(kind === "rest" ? "sleep" : any(Object.keys(ACTS).filter((n) => ACTS[n].kind === kind && n !== act)), true); };
  menu.append(b);
});
const TIPS = "https://github.com/sponsors/Uugsx"; // страница автора для чаевых: если пусто, кнопок нет и мамонт не просит
const BEG_EVERY = 5, FED_FOR = 7 * 864e5; // просит каждое пятое дело, а после перехода на страницу неделю молчит
function tipLink() { const a = outLink("", "Дать на чай", TIPS); a.title = "Откроется страница автора в браузере"; return a; }
if (TIPS) {
  const feed = tipLink(); feed.id = "pet-feed"; feed.textContent = "Скинуть мамонту на еду"; feed.title = "Чаевые автору программы. Откроется страница в браузере";
  $("#joke").after(feed); $("#tips").hidden = false; $("#tips").append(tipLink());
  const top = tipLink(); top.id = "tip-top"; $(".topActions").append(top);
  document.querySelectorAll("#pet-feed, #tips a, #tip-top").forEach((a) => a.addEventListener("click", () => {
    life.tipped = Date.now(); clearTimeout(nextTimer); play("love"); say("Скинешь, и я сыт. Не скинешь, всё равно ищу", true); save();
  }));
}
const facts = el("span"); menu.append(facts);
function meters() {
  menu.querySelectorAll(".need").forEach((b) => { const v = Math.round(life[b.dataset.need]); b.style.setProperty("--v", v + "%"); b.title = v + " %"; });
  facts.textContent = "Живёт у тебя дней: " + (Math.floor((Date.now() - life.born) / 864e5) + 1) + ", убрано куч: " + life.cleaned;
}
function openMenu() { meters(); menu.hidden = false; clearTimeout(menuTimer); menuTimer = setTimeout(() => { if (menu.contains(document.activeElement) || menu.matches(":hover")) openMenu(); else menu.hidden = true; }, 15000); }

/* щелчок даёт шутку, семь щелчков подряд выпускают стадо */
const JOKES = [
  "Сегодня лох не ты",
  "Кто сравнил цены, тот не мамонт",
  "Предоплата незнакомцу. Так и вымерли мамонты",
  "«Последний, забирают сегодня». Ага, и вчера забирали",
  "Скидка 90 %? Понюхай ещё раз",
  "Торг уместен, даже когда «без торга»",
  "Ссылку на «безопасную сделку» прислал продавец? Беги",
  "Дёшево бывает. Бесплатно бывает в мышеловке",
  "На фото новый, в жизни мамонтовый",
  "Продавец спешит? Значит, ты не спеши",
  "Хватит меня тыкать, у меня шерсть лезет",
];
function herd() {
  if (document.querySelector(".herd") || CALM) return;
  const box = el("div", "herd walk"); box.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 9; i++) {
    const one = BODY.cloneNode(true), size = 80 + Math.random() * 90;
    one.style.cssText = "height:" + size + "px;width:" + size * 1.4 + "px;animation-duration:" + (2.6 + Math.random() * 2) + "s;animation-delay:" + i * 0.22 + "s";
    box.append(one);
  }
  document.body.append(box); setTimeout(() => box.remove(), 7000);
}
beast.onclick = () => {
  const now = Date.now(), slept = act && ACTS[act].shut && ACTS[act].kind === "rest", now_ = $("#joke").textContent;
  pokes = now - lastPoke < 1500 ? pokes + 1 : 1; lastPoke = now; halt();
  say(slept ? "Разбудил! Я почти купил во сне айфон" : any(JOKES.filter((j) => tr(j) !== now_)), true);
  life.joy = level(life.joy + 2); save(); openMenu();
  beast.classList.remove("fun"); void beast.offsetWidth; beast.classList.add("fun"); setTimeout(() => beast.classList.remove("fun"), 900);
  if (pokes === 7) { pokes = 0; herd(); }
  plan(4000);
};

/* поиск: во время него ходит вдоль строки (это в стилях), потом радуется или горюет */
let searching = false;
new MutationObserver(() => {
  const busy = $("#home-status").classList.contains("busy");
  if (busy === searching) return;
  searching = busy; clearTimeout(nextTimer);
  if (busy) { halt(); say("Иду по следу низких цен"); return; }
  setTimeout(() => {
    if (searching || act) return;
    const found = document.querySelector("#home-results .lot, #view-home .lot");
    if (CALM) return say(found ? "Нашёл. Проверь, не разводят ли" : "Пусто. Даже мамонта не продают");
    play(found ? any(["party", "trumpet", "dance", "jump"]) : any(["cry", "think"]));
    say(found ? "Нашёл. Проверь, не разводят ли" : "Пусто. Даже мамонта не продают");
  }, 400);
}).observe($("#home-status"), { attributes: true, attributeFilter: ["class"] });
document.addEventListener("visibilitychange", () => { if (document.hidden) { if (act) { halt(); say(""); } save(); } else { age(); plan(); } });

window.pet = { acts: ACTS, life, play, halt, choose };
age(); piles(); meters(); save(); plan(-2500);

/* ---------- Новый год ---------- */
/* гирлянда под вкладками и шапка на мамонте: сами появляются 15 декабря и уходят после 14 января */
function festive(day) { const m = day.getMonth(), d = day.getDate(); return (m === 11 && d >= 15) || (m === 0 && d <= 14); }
if (festive(new Date())) {
  $("#garland").hidden = false;
  put(BODY, "g", "xhat", shape("M113 17c5-9-1-13-11-8C107-5 126-7 136-3c8 4 11 12 11 20z", RED) + dot(102, 10, 5.5, "#fff") + `<rect x="109" y="13" width="42" height="9" rx="4.5" fill="#fff"/>`);
}
