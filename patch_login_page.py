#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Патч сторінки входу Ops-Reporting:
  • повноекранний макет без скролу (як у ЄІС обліку запасів пального)
  • гармонійна сітка: hero + фічі + «як це працює» + авторизація + інфо
  • модальні вікна: Порядок подання, Інструкція, Контакти
  • регламент щоденної звітності окремо для АМПУ та МПРС
  • логіка авторизації та решта функціоналу без змін

Запуск (з кореня репозиторію або з --target):
  python3 patch_login_page.py
  python3 patch_login_page.py --target path/to/index.html
  python3 patch_login_page.py --check-only
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# index.html лежить у корені репо; скрипт — у tools/
REPO_ROOT = ROOT.parent if (ROOT.name == "tools") else ROOT
DEFAULT_TARGET = REPO_ROOT / "index.html"

MARKER_CSS = "/* === OPS LOGIN LANDING (patch) === */"
MARKER_STATE = "/* === OPS LOGIN MODAL STATE (patch) === */"
MARKER_LOGIN = "/* === OPS LOGIN VIEW (patch) === */"

# ---------------------------------------------------------------------------
# CSS: full-viewport login, cards, modals — brand-aligned (teal ministry)
# ---------------------------------------------------------------------------
CSS_BLOCK = r"""
/* === OPS LOGIN LANDING (patch) === */
.ops-login-shell{
  max-width:1180px;width:100%;margin:0 auto;
  display:flex;flex-direction:column;gap:10px;
  height:calc(100vh - 118px);min-height:520px;max-height:900px;
  padding:8px 14px 6px;box-sizing:border-box;
  overflow:hidden;
}
.ops-login-banner{
  flex:0 0 auto;
  background:linear-gradient(135deg,#134e4a 0%,#0f766e 55%,#115e59 100%);
  color:#fff;border-radius:10px;padding:14px 18px 12px;
  display:grid;grid-template-columns:1fr auto;gap:12px;align-items:center;
  box-shadow:0 4px 14px rgba(15,118,110,.22);
}
.ops-login-banner h1{
  margin:0;font-size:clamp(1.05rem,1.6vw,1.35rem);font-weight:800;
  letter-spacing:-.02em;line-height:1.25;color:#fff;
}
.ops-login-banner .ops-sub{
  margin:.28rem 0 0;font-size:.78rem;line-height:1.4;color:rgba(255,255,255,.88);
  max-width:52rem;
}
.ops-login-banner .ops-badge{
  display:inline-flex;align-items:center;gap:.35rem;
  font-size:.65rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;
  background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);
  border-radius:999px;padding:.22rem .7rem;margin-bottom:.35rem;color:#e6f2f1;
}
.ops-login-feats{
  flex:0 0 auto;
  display:grid;grid-template-columns:repeat(4,1fr);gap:8px;
}
.ops-login-feat{
  background:#fff;border:1px solid #d5e0e0;border-radius:8px;
  padding:10px 12px;min-height:0;
  box-shadow:0 1px 2px rgba(0,0,0,.04);
}
.ops-login-feat .t{
  font-size:.72rem;font-weight:700;color:#0f766e;margin:0 0 .2rem;
  display:flex;align-items:center;gap:.35rem;
}
.ops-login-feat .d{font-size:.68rem;line-height:1.35;color:#4b5563;margin:0}
.ops-login-main{
  flex:1 1 auto;min-height:0;
  display:grid;grid-template-columns:1.15fr .95fr;gap:10px;
}
.ops-login-how,.ops-login-authwrap{
  background:#fff;border:1px solid #d5e0e0;border-radius:10px;
  box-shadow:0 1px 3px rgba(0,0,0,.05);
  display:flex;flex-direction:column;min-height:0;overflow:hidden;
}
.ops-login-how{padding:12px 14px}
.ops-login-how h2{
  margin:0 0 8px;font-size:.88rem;font-weight:800;color:#134e4a;
}
.ops-login-steps{
  display:grid;grid-template-columns:1fr 1fr;gap:8px;flex:1;min-height:0;
}
.ops-login-step{
  border:1px solid #e6f2f1;background:#f8fbfb;border-radius:8px;
  padding:10px 11px;display:flex;flex-direction:column;gap:4px;
}
.ops-login-step .n{
  width:22px;height:22px;border-radius:50%;
  background:#0f766e;color:#fff;font-size:.7rem;font-weight:800;
  display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;
}
.ops-login-step .st{font-size:.76rem;font-weight:700;color:#1f2937;margin:0}
.ops-login-step .sd{font-size:.68rem;line-height:1.35;color:#4b5563;margin:0}
.ops-login-authwrap{padding:0;display:grid;grid-template-rows:1fr auto}
.ops-login-auth{
  padding:14px 16px 10px;display:flex;flex-direction:column;gap:10px;min-height:0;
}
.ops-login-auth h2{margin:0;font-size:.95rem;font-weight:800;color:#134e4a}
.ops-login-auth .hint{margin:0;font-size:.72rem;color:#64748b}
.ops-login-role{
  display:grid;grid-template-columns:1fr 1fr;gap:4px;
  background:#e6f2f1;padding:3px;border-radius:8px;
}
.ops-login-role button{
  border:0;border-radius:6px;padding:.55rem .4rem;font-size:.78rem;font-weight:600;
  cursor:pointer;background:transparent;color:#334155;transition:background .15s,color .15s,box-shadow .15s;
}
.ops-login-role button.is-on{
  background:#fff;color:#0f766e;font-weight:800;
  box-shadow:0 1px 3px rgba(15,118,110,.18);
}
.ops-login-field label{
  display:block;font-size:.65rem;font-weight:700;text-transform:uppercase;
  letter-spacing:.04em;color:#64748b;margin-bottom:3px;
}
.ops-login-field input,.ops-login-field select{
  width:100%;padding:.55rem .7rem;border:1px solid #d5e0e0;border-radius:6px;
  font-size:.84rem;background:#fff;color:#1f2937;
}
.ops-login-field input:focus,.ops-login-field select:focus{
  outline:none;border-color:#0f766e;box-shadow:0 0 0 3px rgba(15,118,110,.15);
}
.ops-login-err{
  padding:.5rem .7rem;border-radius:6px;border:1px solid #fecaca;
  background:#fef2f2;color:#b91c1c;font-size:.72rem;font-weight:600;
}
.ops-login-submit{
  width:100%;border:0;border-radius:8px;padding:.7rem 1rem;
  background:#0f766e;color:#fff;font-size:.88rem;font-weight:800;
  cursor:pointer;transition:background .15s;
}
.ops-login-submit:hover{background:#115e59}
.ops-login-footnote{
  text-align:center;font-size:.68rem;color:#94a3b8;padding-top:4px;
  border-top:1px solid #e6f2f1;margin-top:2px;
}
.ops-login-info{
  border-top:1px solid #e6f2f1;background:#f8fbfb;padding:8px 12px 10px;
}
.ops-login-info h3{
  margin:0 0 6px;font-size:.72rem;font-weight:800;color:#134e4a;
  text-transform:uppercase;letter-spacing:.03em;
}
.ops-login-info button{
  width:100%;display:flex;align-items:center;justify-content:space-between;
  gap:8px;text-align:left;background:#fff;border:1px solid #d5e0e0;
  border-radius:6px;padding:.55rem .75rem;margin-bottom:5px;
  font-size:.78rem;font-weight:600;color:#1f2937;cursor:pointer;
  transition:border-color .15s,background .15s;
}
.ops-login-info button:hover{border-color:#0f766e;background:#e6f2f1;color:#0f766e}
.ops-login-info button span.arr{color:#0f766e;font-weight:800}
.ops-login-reg{
  flex:0 0 auto;
  display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;
  background:#134e4a;color:#e6f2f1;border-radius:8px;
  padding:8px 14px;font-size:.72rem;line-height:1.35;
}
.ops-login-reg .tag{
  display:inline-flex;align-items:center;gap:.3rem;
  background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.2);
  border-radius:999px;padding:.15rem .55rem;font-weight:700;font-size:.68rem;
  white-space:nowrap;
}
.ops-login-reg .tag.warn{background:#b45309;border-color:#b45309;color:#fff}
.ops-login-reg .sep{opacity:.45}
.ops-login-status{
  margin-left:auto;display:inline-flex;align-items:center;gap:.35rem;
  font-size:.68rem;font-weight:600;color:#a7f3d0;
}
.ops-login-status .dot{
  width:7px;height:7px;border-radius:50%;background:#34d399;
  box-shadow:0 0 0 3px rgba(52,211,153,.25);
}
/* Modals */
.ops-modal-backdrop{
  position:fixed;inset:0;z-index:80;
  background:rgba(15,39,68,.45);backdrop-filter:blur(3px);
  display:flex;align-items:center;justify-content:center;padding:16px;
}
.ops-modal{
  width:min(560px,100%);max-height:min(78vh,640px);
  background:#fff;border-radius:12px;border:1px solid #d5e0e0;
  box-shadow:0 20px 50px rgba(15,39,68,.25);
  display:flex;flex-direction:column;overflow:hidden;
}
.ops-modal-hd{
  display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:14px 16px;border-bottom:1px solid #e6f2f1;background:#f8fbfb;
}
.ops-modal-hd h3{margin:0;font-size:.95rem;font-weight:800;color:#134e4a}
.ops-modal-hd button{
  border:0;background:#e6f2f1;color:#134e4a;width:30px;height:30px;
  border-radius:8px;font-size:1.1rem;font-weight:700;cursor:pointer;line-height:1;
}
.ops-modal-hd button:hover{background:#0f766e;color:#fff}
.ops-modal-bd{
  padding:14px 16px 18px;overflow:auto;font-size:.82rem;line-height:1.5;color:#334155;
}
.ops-modal-bd h4{margin:12px 0 4px;font-size:.82rem;font-weight:800;color:#0f766e}
.ops-modal-bd h4:first-child{margin-top:0}
.ops-modal-bd ul{margin:4px 0 8px;padding-left:1.15rem}
.ops-modal-bd li{margin:.2rem 0}
.ops-modal-bd p{margin:0 0 8px}
.ops-modal-bd code{
  font-family:"JetBrains Mono",ui-monospace,monospace;font-size:.75rem;
  background:#e6f2f1;padding:.05rem .3rem;border-radius:3px;color:#134e4a;
}
@media (max-width:900px){
  .ops-login-shell{height:auto;max-height:none;overflow:auto;min-height:0}
  .ops-login-feats{grid-template-columns:1fr 1fr}
  .ops-login-main{grid-template-columns:1fr}
  .ops-login-steps{grid-template-columns:1fr}
}
@media (max-width:560px){
  .ops-login-feats{grid-template-columns:1fr}
  .ops-login-banner{grid-template-columns:1fr}
}
html[data-theme=dark] .ops-login-feat,
html[data-theme=dark] .ops-login-how,
html[data-theme=dark] .ops-login-authwrap,
html[data-theme=dark] .ops-modal{background:#0b1324;border-color:#1e293b;color:#e2e8f0}
html[data-theme=dark] .ops-login-feat .d,
html[data-theme=dark] .ops-login-step .sd,
html[data-theme=dark] .ops-login-auth .hint{color:#94a3b8}
html[data-theme=dark] .ops-login-step{background:#111c33;border-color:#1e293b}
html[data-theme=dark] .ops-login-step .st,
html[data-theme=dark] .ops-login-auth h2,
html[data-theme=dark] .ops-login-how h2,
html[data-theme=dark] .ops-login-info h3,
html[data-theme=dark] .ops-modal-hd h3{color:#e2e8f0}
html[data-theme=dark] .ops-login-role{background:#111c33}
html[data-theme=dark] .ops-login-role button.is-on{background:#0f172a;color:#5eead4}
html[data-theme=dark] .ops-login-field input,
html[data-theme=dark] .ops-login-field select{background:#0f172a;border-color:#334155;color:#f1f5f9}
html[data-theme=dark] .ops-login-info{background:#111c33;border-color:#1e293b}
html[data-theme=dark] .ops-login-info button{background:#0f172a;border-color:#334155;color:#e2e8f0}
html[data-theme=dark] .ops-modal-hd{background:#111c33;border-color:#1e293b}
html[data-theme=dark] .ops-modal-bd{color:#cbd5e1}
"""

# ---------------------------------------------------------------------------
# React: modal state line (inserted after mode/entCode states)
# ---------------------------------------------------------------------------
STATE_SNIPPET = (
    '    var _loginModal=React.useState(null),loginModal=_loginModal[0],setLoginModal=_loginModal[1]; '
    '/* === OPS LOGIN MODAL STATE (patch) === */\n'
)

# ---------------------------------------------------------------------------
# New login view (replaces entire if(!sess){ return h(...); } block)
# Auth handlers unchanged.
# ---------------------------------------------------------------------------
LOGIN_VIEW = r'''    if(!sess){
      /* === OPS LOGIN VIEW (patch) === */
      var closeModal=function(){setLoginModal(null);};
      var modalTitle={procedure:"Порядок подання звітності",guide:"Інструкція користувача",contacts:"Контакти технічної підтримки"}[loginModal]||"";
      var modalBody=null;
      if(loginModal==="procedure"){
        modalBody=h("div",null,
          h("h4",null,"Щоденна звітність — ДП «АМПУ»"),
          h("p",null,"Завантажуються файли оперативних бюлетенів у форматі PDF або Word (.docx):"),
          h("ul",null,
            h("li",null,"Оперативний бюлетень АМПУ (стан портів, каналів, енергозабезпечення, інциденти);"),
            h("li",null,"Льодові бюлетені ",h("code",null,"Л-1"),", ",h("code",null,"Л-2"),", ",h("code",null,"Л-3")," … (льодова обстановка, рівні води, вітер, судна).")
          ),
          h("p",null,"Система розпізнає тип, дату й час із тексту документа. Повторне завантаження того самого слота дати/часу блокується — для правок використовуйте «✏️ Коригувати» у Реєстрі."),
          h("h4",null,"Щоденна звітність — КП «МПРС»"),
          h("p",null,"Завантажується ",h("strong",null,"добовий звіт")," (оперативна інформація КП «МПРС») у PDF або Word: показники SAR, Safety, готовність ДМРКЦ / ГМЗЛБ, додатки."),
          h("h4",null,"Як подати"),
          h("ul",null,
            h("li",null,"Увійдіть як підприємство → вкладка «Подати звіт»."),
            h("li",null,"Перетягніть файл(и) у зону пакетного завантаження або оберіть з диска."),
            h("li",null,"Після розпізнавання звіт з’явиться в Реєстрі, Календарі та на дашборді.")
          ),
          h("h4",null,"Регламент"),
          h("p",null,"Подання — щодня за підсумками доби. Льодові бюлетені нумеруються послідовно (Л-1, Л-2 …). Звичайний бюлетень АМПУ та льодовий Л можуть мати однаковий час (напр. 06:00) після застосування SQL-фіксу слотів.")
        );
      } else if(loginModal==="guide"){
        modalBody=h("div",null,
          h("h4",null,"Вхід"),
          h("ul",null,
            h("li",null,"Адміністратор: пароль — одне з чисел ",h("code",null,"2101–2110"),"."),
            h("li",null,"Підприємство: оберіть код зі списку та введіть пароль, призначений адміністратором.")
          ),
          h("h4",null,"Основні вкладки"),
          h("ul",null,
            h("li",null,h("strong",null,"Огляд")," — KPI, графіки, GIS-карта шляхів."),
            h("li",null,h("strong",null,"Подати звіт")," — пакетне завантаження PDF/DOCX."),
            h("li",null,h("strong",null,"Реєстр")," — список звітів, коригування, статуси."),
            h("li",null,h("strong",null,"❄ Льодова обстановка")," — таблиця об’єктів, тренди, вітер, погода."),
            h("li",null,h("strong",null,"Інциденти")," — журнал безпекових подій з бюлетенів АМПУ."),
            h("li",null,h("strong",null,"Адміністрування")," (лише адмін) — паролі, шаблони форм, поштові джерела, експорт Word/JSON.")
          ),
          h("h4",null,"Дублікати"),
          h("p",null,"Якщо звіт за дату/час уже є — не завантажуйте повторно. Відкрийте Реєстр → «✏️ Коригувати». Той самий файл за ім’ям також вважається дублікатом.")
        );
      } else if(loginModal==="contacts"){
        modalBody=h("div",null,
          h("h4",null,"Технічна підтримка"),
          h("p",null,"Міністерство з відновлення, інфраструктури та транспорту України"),
          h("p",null,"Департамент морського та внутрішнього водного транспорту"),
          h("ul",null,
            h("li",null,"Питання доступу та паролів підприємств — адміністратор системи (Root)."),
            h("li",null,"Помилки розпізнавання PDF/DOCX — надішліть файл і час спроби адміністратору."),
            h("li",null,"Синхронізація з пошти (Outlook) — скрипт ",h("code",null,"ops_outlook_sync.py"),", журнал у вкладці Адміністрування.")
          ),
          h("h4",null,"Репозиторій"),
          h("p",null,"Документація та оновлення: репозиторій Ops-Reporting (GitHub). Детальна інструкція — файл USER_GUIDE.md.")
        );
      }
      return h("div",{id:"tabPanel",className:"ops-login-shell"},
        h("div",{className:"ops-login-banner"},
          h("div",null,
            h("div",{className:"ops-badge"},"⚓ OPS-REPORTING · АНАЛІТИЧНИЙ ЦЕНТР"),
            h("h1",null,"Оперативний облік звітів від ДП"),
            h("p",{className:"ops-sub"},"Консолідована система збору, розпізнавання та аналізу оперативної звітності підприємств морського та внутрішнього водного транспорту — ДП «АМПУ» та КП «МПРС».")
          ),
          h("div",{style:{textAlign:"right"}},
            h("div",{style:{fontSize:"2.4rem",lineHeight:1}},"⚓")
          )
        ),
        h("div",{className:"ops-login-feats"},
          h("div",{className:"ops-login-feat"},
            h("div",{className:"t"},"📄 Розпізнавання"),
            h("p",{className:"d"},"PDF і Word: добові МПРС, бюлетені АМПУ, льодові Л-1 / Л-2 / …")
          ),
          h("div",{className:"ops-login-feat"},
            h("div",{className:"t"},"📊 KPI та аналітика"),
            h("p",{className:"d"},"Порти, канали, SAR, Safety, тренди льоду та вплив вітру.")
          ),
          h("div",{className:"ops-login-feat"},
            h("div",{className:"t"},"🗺 GIS-карта"),
            h("p",{className:"d"},"Суліна, Бистре, БДЛК/ХМК, морський коридор — статус у реальному часі.")
          ),
          h("div",{className:"ops-login-feat"},
            h("div",{className:"t"},"🔒 Захищений доступ"),
            h("p",{className:"d"},"Паролі підприємств, роль адміністратора, журнал дій у системі.")
          )
        ),
        h("div",{className:"ops-login-main"},
          h("div",{className:"ops-login-how"},
            h("h2",null,"Як це працює"),
            h("div",{className:"ops-login-steps"},
              h("div",{className:"ops-login-step"},
                h("span",{className:"n"},"1"),
                h("p",{className:"st"},"Увійдіть"),
                h("p",{className:"sd"},"Оберіть роль (адміністратор або підприємство) та введіть пароль. Система веде сесію в браузері.")
              ),
              h("div",{className:"ops-login-step"},
                h("span",{className:"n"},"2"),
                h("p",{className:"st"},"Подайте звіт"),
                h("p",{className:"sd"},"Завантажте PDF/DOCX: добовий МПРС, бюлетень АМПУ або льодовий Л. Дата й час визначаються автоматично.")
              ),
              h("div",{className:"ops-login-step"},
                h("span",{className:"n"},"3"),
                h("p",{className:"st"},"Аналітика"),
                h("p",{className:"sd"},"KPI, календар, реєстр, карта шляхів і вкладка льодової обстановки оновлюються після збереження.")
              ),
              h("div",{className:"ops-login-step"},
                h("span",{className:"n"},"4"),
                h("p",{className:"st"},"Контроль і довідки"),
                h("p",{className:"sd"},"Адміністратор формує Word-довідки, керує паролями та поштовим автоімпортом.")
              )
            )
          ),
          h("div",{className:"ops-login-authwrap"},
            h("div",{className:"ops-login-auth"},
              h("div",null,
                h("h2",null,"Авторизація"),
                h("p",{className:"hint"},"Оберіть роль та введіть пароль для входу в систему")
              ),
              h("div",{className:"ops-login-role"},
                h("button",{type:"button",className:mode==="admin"?"is-on":"",onClick:function(){setMode("admin");setErr("");}},"Адміністратор"),
                h("button",{type:"button",className:mode==="enterprise"?"is-on":"",onClick:function(){setMode("enterprise");setErr("");}},"Підприємство")
              ),
              h("div",{className:"space-y-2.5"},
                mode==="enterprise"&&h("div",{className:"ops-login-field"},
                  h("label",null,"Підприємство"),
                  h("select",{value:entCode,onChange:function(e){setEntCode(e.target.value);}},
                    db.enterprises.map(function(e){return h("option",{key:e.code,value:e.code},e.shortName+" ("+e.code+")");})
                  )
                ),
                h("div",{className:"ops-login-field"},
                  h("label",null,"Пароль доступу"),
                  h("input",{type:"password",value:pass,onChange:function(e){setPass(e.target.value);},onKeyDown:function(e){if(e.key==="Enter")$("loginSubmitBtn")?.click();},placeholder:"Введіть пароль",autoComplete:"current-password"})
                )
              ),
              err&&h("div",{className:"ops-login-err"},err),
              h("button",{id:"loginSubmitBtn",type:"button",className:"ops-login-submit",onClick:function(){
                setErr("");
                if(mode==="admin"){if(!isAdminPassword(pass)){setErr("Невірний пароль адміністратора (допустимо 2101–2110)");return;}var s2={role:"admin",enterpriseId:null};sessionStorage.setItem(SESS_KEY,JSON.stringify(s2));setSess(s2);setPass("");return;}
                var ent=db.enterprises.find(function(e){return e.code===entCode;});if(!ent||!ent.pass){setErr("Пароль підприємства ще не призначено адміністратором.");return;}if(hashStr(pass.trim())!==ent.pass){setErr("Невірний пароль підприємства.");return;}var s3={role:"enterprise",enterpriseId:ent.id};sessionStorage.setItem(SESS_KEY,JSON.stringify(s3));setSess(s3);setPass("");
              }},"Увійти в систему →"),
              h("div",{className:"ops-login-footnote"},"Доступ надається уповноваженим користувачам")
            ),
            h("div",{className:"ops-login-info"},
              h("h3",null,"Інформація для підприємств"),
              h("button",{type:"button",onClick:function(){setLoginModal("procedure");}},
                h("span",null,"Порядок подання звітності"),h("span",{className:"arr"},"→")
              ),
              h("button",{type:"button",onClick:function(){setLoginModal("guide");}},
                h("span",null,"Інструкція користувача"),h("span",{className:"arr"},"→")
              ),
              h("button",{type:"button",onClick:function(){setLoginModal("contacts");}},
                h("span",null,"Контакти технічної підтримки"),h("span",{className:"arr"},"→")
              )
            )
          )
        ),
        h("div",{className:"ops-login-reg"},
          h("span",{className:"tag warn"},"⚠ РЕГЛАМЕНТ"),
          h("span",null,h("strong",null,"АМПУ:")," оперативний бюлетень + льодові ",h("code",{style:{background:"rgba(255,255,255,.15)",padding:"0 4px",borderRadius:"3px"}},"Л-1 / Л-2 / …")),
          h("span",{className:"sep"},"·"),
          h("span",null,h("strong",null,"МПРС:")," добовий звіт (оперативна інформація)"),
          h("span",{className:"sep"},"·"),
          h("span",null,"Подання — щодня за підсумками доби"),
          h("span",{className:"ops-login-status"},h("span",{className:"dot"}), " Система працює у штатному режимі")
        ),
        loginModal&&h("div",{className:"ops-modal-backdrop",onClick:function(e){if(e.target===e.currentTarget)closeModal();}},
          h("div",{className:"ops-modal",role:"dialog","aria-modal":"true"},
            h("div",{className:"ops-modal-hd"},
              h("h3",null,modalTitle),
              h("button",{type:"button",onClick:closeModal,"aria-label":"Закрити"},"×")
            ),
            h("div",{className:"ops-modal-bd"},modalBody)
          )
        )
      );
    }
'''


def require_index(path: Path) -> Path:
    if not path.exists():
        print(f"ПОМИЛКА: файл не знайдено: {path}", file=sys.stderr)
        sys.exit(1)
    if not path.is_file() or path.stat().st_size < 10_000:
        print(f"ПОМИЛКА: некоректний index.html: {path}", file=sys.stderr)
        sys.exit(1)
    return path


def backup(path: Path) -> Path:
    bak = path.with_suffix(path.suffix + ".bak-login")
    shutil.copy2(path, bak)
    return bak


def already_patched(text: str) -> bool:
    return MARKER_CSS in text and MARKER_LOGIN in text and MARKER_STATE in text


def insert_css(text: str) -> str:
    if MARKER_CSS in text:
        return text
    # Insert before closing </style>
    idx = text.find("</style>")
    if idx < 0:
        raise RuntimeError("Не знайдено </style>")
    return text[:idx] + CSS_BLOCK + "\n" + text[idx:]


def insert_state(text: str) -> str:
    if MARKER_STATE in text:
        return text
    # After mode / entCode state declarations
    m = re.search(
        r'(var _mode=React\.useState\("admin"\),mode=_mode\[0\],setMode=_mode\[1\];\s*\n'
        r'\s*var _entCode=React\.useState\([^;]+;\s*\n)',
        text,
    )
    if not m:
        # looser fallback
        m = re.search(r'(var _entCode=React\.useState\([^;]+;\s*\n)', text)
        if not m:
            raise RuntimeError("Не знайдено оголошення state для mode/entCode")
        return text[: m.end()] + STATE_SNIPPET + text[m.end() :]
    return text[: m.end()] + STATE_SNIPPET + text[m.end() :]


def replace_login_view(text: str) -> str:
    start_markers = [
        '    if(!sess){\n      return h("div",{id:"tabPanel"',
        '    if(!sess){\n      /* === OPS LOGIN VIEW (patch) === */',
    ]
    start = -1
    for sm in start_markers:
        start = text.find(sm)
        if start >= 0:
            break
    if start < 0:
        raise RuntimeError(
            "Не знайдено блок if(!sess){ return h(\"div\",{id:\"tabPanel\"...}. "
            "Можливо, структура index.html змінена."
        )
    end_marker = "\n\n    var filteredReports="
    end = text.find(end_marker, start)
    if end < 0:
        # alternate
        end_marker = "\n    var filteredReports="
        end = text.find(end_marker, start)
        if end < 0:
            raise RuntimeError("Не знайдено кінець блоку login (var filteredReports).")
        # include only up to before filteredReports; keep one newline
        return text[:start] + LOGIN_VIEW.rstrip() + "\n" + text[end:]
    return text[:start] + LOGIN_VIEW.rstrip() + "\n" + text[end:]


def apply(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if already_patched(text):
        print("Патч сторінки входу вже застосовано. Повторно замінюю view (ідемпотентно).")
    bak = backup(path)
    print(f"Резервна копія: {bak}")

    text = insert_css(text)
    text = insert_state(text)
    text = replace_login_view(text)

    path.write_text(text, encoding="utf-8")
    print(f"Оновлено: {path} ({path.stat().st_size:,} байт)")
    print("Перевірте: відкрийте index.html → сторінка входу без скролу, три модалки, регламент АМПУ/МПРС.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Патч повноекранної сторінки входу Ops-Reporting")
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()
    target = require_index(args.target.resolve())
    text = target.read_text(encoding="utf-8")
    ok = already_patched(text)
    print(f"Файл: {target}")
    print(f"  [{'OK' if ok else '—'}] login landing patch")
    if args.check_only:
        sys.exit(0 if ok else 2)
    apply(target)


if __name__ == "__main__":
    main()
