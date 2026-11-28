#pragma once

/* Build-time metadata helpers shared by the web UI and the console. */

#include <stddef.h>
#include <stdio.h>
#include <string.h>

/* esp_app_desc_t.date is the compiler's __DATE__, i.e. always the English
 * "Nov 25 2026" form. Render an ISO date (YYYY-MM-DD) instead so the UI and
 * the console read the same in every language; anything unexpected falls
 * back to the original string. */
static inline void format_build_date(const char *date, char *out, size_t out_len) {
    static const char months[] = "JanFebMarAprMayJunJulAugSepOctNovDec";
    char month[4] = {0};
    int day = 0, year = 0;

    if (date != NULL && sscanf(date, "%3s %d %d", month, &day, &year) == 3 && year > 2000) {
        const char *p = strstr(months, month);
        if (p != NULL && (p - months) % 3 == 0) {
            int mon = (int)((p - months) / 3) + 1;
            /* Digits are written by hand: it keeps -Wformat-truncation quiet
             * and the fields are fixed width anyway. */
            char tmp[11];
            tmp[0] = (char)('0' + (year / 1000) % 10);
            tmp[1] = (char)('0' + (year / 100) % 10);
            tmp[2] = (char)('0' + (year / 10) % 10);
            tmp[3] = (char)('0' + year % 10);
            tmp[4] = '-';
            tmp[5] = (char)('0' + (mon / 10) % 10);
            tmp[6] = (char)('0' + mon % 10);
            tmp[7] = '-';
            tmp[8] = (char)('0' + (day / 10) % 10);
            tmp[9] = (char)('0' + day % 10);
            tmp[10] = '\0';
            size_t n = strlen(tmp);
            if (out_len == 0) return;
            if (n >= out_len) n = out_len - 1;
            memcpy(out, tmp, n);
            out[n] = '\0';
            return;
        }
    }
    if (out_len == 0) return;
    snprintf(out, out_len, "%s", date != NULL ? date : "unknown");
}
