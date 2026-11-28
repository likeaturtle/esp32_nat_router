/* Shared markup helpers for the web UI theme. */
#ifndef THEME_H
#define THEME_H

/* Product mark: cloud logo (Font Awesome Free 7.3.1, cloud-regular), same
 * artwork as the favicon. Fill follows the top bar ink colour. */
#define THEME_BRAND_SVG \
    "<svg width='18' height='18' viewBox='0 0 640 640' fill='currentColor' aria-hidden='true'>" \
    "<path d='M112 256C112 167.6 183.6 96 272 96C319.1 96 361.4 116.4 390.7 148.7C401.3 145.6 412.5 144 424 144C490.3 144 544 197.7 544 264C544 277.2 541.9 289.9 537.9 301.8C579.5 322.9 608 366.1 608 416C608 486.7 550.7 544 480 544L176 544C96.5 544 32 479.5 32 400C32 343.2 64.9 294.1 112.7 270.6C112.3 265.8 112 260.9 112 256zM272 144C210.1 144 160 194.1 160 256C160 264.4 160.9 272.6 162.7 280.5C165.4 292.6 158.4 304.8 146.6 308.6C107.9 321 80 357.3 80 400C80 453 123 496 176 496L480 496C524.2 496 560 460.2 560 416C560 378.6 534.3 347.1 499.5 338.4C492 336.5 485.9 331.2 483 324.1C480.1 317 480.9 308.9 485 302.4C492 291.3 496 278.2 496 264.1C496 224.3 463.8 192.1 424 192.1C412.9 192.1 402.5 194.6 393.2 199C382.7 204 370.1 200.7 363.4 191.2C343.1 162.6 309.7 144.1 272.1 144.1z'/></svg>"

/* <head> + <body>; the page supplies its own <title>. */
#define THEME_DOC_OPEN(title) \
    "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>" \
    "<meta name='viewport' content='width=device-width, initial-scale=1'>" \
    "<title>" title "</title>" \
    "<link rel='icon' href='/favicon.png'>" \
    "<link rel='stylesheet' href='/style.css'>" \
    "<script src='/i18n.js'></script>" \
    "</head><body>"

/* Brand bar, ends with the action slot open so the logout link can be
 * streamed conditionally. Close it with THEME_TOPBAR_CLOSE. */
#define THEME_TOPBAR_OPEN \
    "<header class='topbar'><div class='topbar-in'>" \
    "<a class='brand' href='/' aria-label='ESP32 NAT Router home'>" \
    "<span class='brand-mark'>" THEME_BRAND_SVG "</span>" \
    "<span class='brand-text'><span class='brand-name'>ESP32 NAT Router</span>" \
    "<span class='brand-sub'>Web UI</span></span>" \
    "</a><div class='topbar-actions'>"

#define THEME_TOPBAR_CLOSE \
    "</div></div></header><main id='container'>"

#define THEME_LOGOUT \
    "<a class='logout' href='/?logout=1'>" \
    "<svg width='11' height='11' viewBox='0 0 12 12' fill='none' stroke='currentColor' " \
    "stroke-width='1.3' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>" \
    "<path d='M5 2H2.5A1.5 1.5 0 0 0 1 3.5v5A1.5 1.5 0 0 0 2.5 10H5M8 8.5 10.5 6 8 3.5M10.5 6H4.5'/></svg>" \
    "Log out</a>"

#define THEME_FOOTER \
    "<footer class='foot'><span>ESP32 NAT Router</span><span class='sep'>/</span>" \
    "<a href='https://github.com/martin-ger/esp32_nat_router' target='_blank' rel='noopener'>Source code</a></footer>"

#define THEME_HOME_ROW \
    "<div class='home-row'><a class='btn-home' href='/'>&#8592; Home</a></div>"

#define THEME_PAGE_END \
    "</main></body></html>"

#endif /* THEME_H */
