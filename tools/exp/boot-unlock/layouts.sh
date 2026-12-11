# Test passwords per start-up layout, and the PHYSICAL keys a person with that
# keyboard presses to type them (QEMU qcodes = key positions on a US/ISO board;
# "shift-2" = Shift+2, "alt_r-q" = AltGr+Q). If the prompt uses the right
# layout, the keys produce PW_xx and the slot opens; with any other layout
# they produce something else and it fails. Sourced by host and guest.
# Each layout has its own LUKS keyslot (cheap pbkdf2, see guest/prep.sh).
LAYOUTS="us de fr es gb pl tr"
PW_us='Flint-us1';  KEYS_us='shift-f l i n t minus u s 1'
PW_de='zyäö@-ß';    KEYS_de='y z apostrophe semicolon alt_r-q slash minus'       # QWERTZ, AltGr @
PW_fr='azqwmé2@';   KEYS_fr='q w a z semicolon 2 shift-2 alt_r-0'                 # AZERTY, AltGr @
PW_es='ñ¡@ç';       KEYS_es='semicolon equal alt_r-2 backslash'
PW_gb='"@#£';       KEYS_gb='shift-2 shift-apostrophe backslash shift-3'
PW_pl='ąłż1';       KEYS_pl='alt_r-a alt_r-l alt_r-z 1'                           # Polish programmer's: AltGr letters
PW_tr='ışğ1';       KEYS_tr='i semicolon bracket_left 1'                          # Turkish Q
# The "user's password" slot with Flint's real argon2id settings:
PW_main='flintstone'; KEYS_main='f l i n t s t o n e'
