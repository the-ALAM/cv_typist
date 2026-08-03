// ---- ACTE Generated Cover Letter ----
// Self-contained: no external package imports (avoids font/network deps).
// Rendered by CoverLetterRenderer from CoverLetterContent.

#set document(lang: "{{ language }}")
#set page(paper: "a4", margin: (x: 2.4cm, y: 2.2cm))
#set text(font: "New Computer Modern", size: 11pt, lang: "{{ language }}")
#set par(justify: false, leading: 0.55em)

{{ salutation | te_par }}

{% for p in paragraphs %}
{{ p | te_par }}

{% endfor %}

#v(1.2em)
{{ sign_off | te_par }}
{% if author %}
#v(1.8em)
{{ author | te_par }}
{% endif %}
