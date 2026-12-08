#include "pc_cli.h"

#include <math.h>
#include <string.h>

typedef enum {
    CONNECT, QUIT, REZERO, GETDARK, RESETDARK, GE, SA, GA, GETTYPE, GETSOFTVER,
    HELP, COMPANY, GETSLIT, GETSAMPLE, BOOT, GETSLIP, UD, GETSN, SETSN,
    CURVE_GET, CURVE_SET, CURVE_SAVE, UNKNOWN,
} Command;

static const char *const command_names[] = {
    "connect", "quit", "rezero", "getdark", "resetdark", "ge", "sa", "ga", "gettype",
    "getsoftver", "help", "company", "getslit", "getsample", "boot", "getslip",
    "ud", "getsn", "setsn", "curve-get", "curve-set", "curve-save",
};

static void text(const PcCli *cli, const char *value)
{
    cli->io.write(value, strlen(value));
}

static void reply(const PcCli *cli, const char *value)
{
    text(cli, value);
    text(cli, "\r\n>");
}

static bool bad_argument(const PcCli *cli)
{
    reply(cli, "Bad Argument");
    return false;
}

static void digits(const PcCli *cli, uint32_t value, unsigned width)
{
    char buffer[10];
    char *start = buffer + sizeof buffer;
    do {
        *--start = (char)('0' + value % 10u);
        value /= 10u;
    } while (value || (size_t)(buffer + sizeof buffer - start) < width);
    cli->io.write(start, (size_t)(buffer + sizeof buffer - start));
}

static void numeric_line(const PcCli *cli, unsigned value)
{
    digits(cli, value, 0);
    text(cli, "\r\n");
}

static void fixed(const PcCli *cli, float value, unsigned whole_width, unsigned decimals)
{
    static const unsigned scales[] = {1, 10, 100, 1000, 10000, 100000, 1000000};
    const unsigned scale = scales[decimals];
    if (!isfinite(value) || fabsf(value) > 999999.0f) {
        text(cli, "NaN");
        return;
    }
    const double absolute = fabsf(value);
    uint32_t whole = (uint32_t)absolute;
    uint32_t fraction = (uint32_t)((absolute - whole) * scale + 0.5);
    if (fraction == scale) {
        fraction = 0;
        ++whole;
    }
    if (value < 0 && (whole || fraction)) text(cli, "-");
    digits(cli, whole, whole_width);
    text(cli, ".");
    digits(cli, fraction, decimals);
}

static bool parse_uint(const char *string, unsigned max, unsigned *out)
{
    if (!string || !*string) return false;
    unsigned value = 0;
    for (const char *position = string; *position; ++position) {
        if (*position < '0' || *position > '9') return false;
        const unsigned digit = (unsigned)(*position - '0');
        if (value > max / 10u || (value == max / 10u && digit > max % 10u)) return false;
        value = value * 10u + digit;
    }
    *out = value;
    return true;
}

static bool parse_float(const char *string, float low, float high, unsigned decimals, float *out)
{
    if (!string || !*string) return false;
    const char *position = string;
    if (*position == '+' || *position == '-') ++position;
    double value = 0;
    unsigned digits_seen = 0;
    while (*position >= '0' && *position <= '9') {
        value = value * 10 + (*position++ - '0');
        ++digits_seen;
        if (value > 1000) return false;
    }
    if (*position == '.') {
        ++position;
        unsigned fractional = 0;
        for (double place = 0.1; *position >= '0' && *position <= '9'; ++position, place *= 0.1) {
            if (fractional++ < decimals) value += (*position - '0') * place;
            else if (*position != '0') return false;
            ++digits_seen;
        }
    }
    if (*position || !digits_seen) return false;
    const float result = (float)(*string == '-' ? -value : value);
    if (result < low || result > high) return false;
    *out = result;
    return true;
}

static bool curve_update(PcCurve *curve, const char *field, const char *value)
{
    unsigned parsed;
    if (!strcmp(field, "m")) return parse_float(value, -999.9999f, 999.9999f, 4, &curve->m);
    if (!strcmp(field, "k")) return parse_float(value, -999.9999f, 999.9999f, 4, &curve->k);
    if (!strcmp(field, "p")) {
        float multiplier;
        if (!parse_float(value, 1, 255, 0, &multiplier)) return false;
        curve->multiplier = multiplier;
        return true;
    }
    if (!strcmp(field, "amax")) return parse_float(value, 0, 3.0f, 3, &curve->absorbance_max);
    if (!strcmp(field, "wl") && parse_uint(value, 1100, &parsed) && parsed >= 320) {
        curve->wavelength_nm = (uint16_t)parsed;
        return true;
    }
    if (!strcmp(field, "l") && parse_uint(value, 255, &parsed) && parsed >= 1) {
        curve->path_mm = (uint16_t)parsed;
        return true;
    }
    if (!strcmp(field, "n") && parse_uint(value, 9, &parsed) && parsed >= 1) {
        curve->replicates = (uint8_t)parsed;
        return true;
    }
    return false;
}

static void curve_reply(const PcCli *cli, unsigned slot, const PcCurve *curve)
{
    text(cli, "curve=");
    digits(cli, slot, 0);
    text(cli, "\twl=");
    digits(cli, curve->wavelength_nm, 0);
    text(cli, "\tm=");
    fixed(cli, curve->m, 0, 4);
    text(cli, "\tk=");
    fixed(cli, curve->k, 0, 4);
    text(cli, "\tP=");
    fixed(cli, curve->multiplier, 0, 4);
    text(cli, "\tL=");
    digits(cli, curve->path_mm, 0);
    text(cli, "\tAmax=");
    fixed(cli, curve->absorbance_max, 0, 3);
    text(cli, "\tn=");
    digits(cli, curve->replicates, 0);
    reply(cli, "");
}

static char *next_word(char **rest)
{
    if (!*rest) return NULL;
    char *word = *rest;
    char *end = strchr(word, ' ');
    if (end) *end++ = '\0';
    *rest = end;
    return word;
}

static bool curve_command(PcCli *cli, Command command, char *argument)
{
    unsigned slot;
    if (!parse_uint(next_word(&argument), PC_CURVE_LAST_SLOT, &slot) || !slot ||
        (command != CURVE_SET && argument)) {
        return bad_argument(cli);
    }
    if (command == CURVE_SAVE) {
        if (cli->pending_slot != slot) {
            reply(cli, "No Pending Curve");
            return false;
        }
        if (!cli->io.save_curve((uint8_t)slot, &cli->pending)) {
            reply(cli, "Storage Error");
            return false;
        }
        cli->pending_slot = 0;
        reply(cli, "OK");
        return true;
    }
    if (command == CURVE_SET && cli->pending_slot && cli->pending_slot != slot) {
        reply(cli, "Curve Pending");
        return false;
    }
    PcCurve curve;
    if (cli->pending_slot == slot) {
        curve = cli->pending;
    } else if (!cli->io.load_curve((uint8_t)slot, &curve)) {
        reply(cli, "Storage Error");
        return false;
    }
    if (command == CURVE_GET) {
        curve_reply(cli, slot, &curve);
        return true;
    }
    char *field = next_word(&argument);
    char *value = next_word(&argument);
    if (!field || argument || !curve_update(&curve, field, value)) return bad_argument(cli);
    cli->pending = curve;
    cli->pending_slot = (uint8_t)slot;
    reply(cli, "OK");
    return true;
}

static void close_session(PcCli *cli)
{
    cli->connected = false;
    cli->pending_slot = 0;
}

void pc_cli_init(PcCli *cli, const PcCliIo *io, uint8_t initial_gain)
{
    memset(cli, 0, sizeof *cli);
    cli->io = *io;
    cli->gain = initial_gain;
    memcpy(cli->serial, "SN26040011024", sizeof cli->serial);
    if (io->load_serial) {
        char saved[sizeof cli->serial];
        if (io->load_serial(saved)) memcpy(cli->serial, saved, sizeof cli->serial);
    }
    for (unsigned index = 0; index < 8; ++index) cli->dark[index] = (uint16_t)(10u << index);
}

void pc_cli_disconnect(PcCli *cli)
{
    close_session(cli);
    cli->length = 0;
    cli->bad_line = false;
    cli->after_cr = false;
}

bool pc_cli_connected(const PcCli *cli)
{
    return cli->connected;
}

void pc_cli_drop_input(PcCli *cli)
{
    cli->length = 0;
    cli->bad_line = true;
    cli->after_cr = false;
}

static Command find_command(const char *name)
{
    for (unsigned command = 0; command < UNKNOWN; ++command) {
        if (!strcmp(command_names[command], name)) return (Command)command;
    }
    return UNKNOWN;
}

static bool dispatch(PcCli *cli)
{
    char *argument = cli->line;
    char *name = next_word(&argument);
    Command command = find_command(name);
    if (command == UNKNOWN) {
        reply(cli, "Invalid Command.");
        return false;
    }
    if (argument && command != GE && command != SA && command != SETSN && command < CURVE_GET)
        return bad_argument(cli);
    switch (command) {
        case CONNECT:
            if (!cli->connected) reply(cli, "ok.");
            cli->connected = true;
            return true;
        case HELP:
            text(cli, "Command List:\r\n");
            for (unsigned index = 0; index <= SETSN; ++index) {
                text(cli, command_names[index]);
                text(cli, "\r\n");
            }
            text(cli, ">");
            return true;
        case COMPANY:
            reply(cli, "Ecros Group");
            return true;
        case BOOT:
            reply(cli, cli->connected ? "Not Supported! Please Power Off!" : "Disconnected");
            return true;
        default:
            if (!cli->connected) return false;
            break;
    }

    unsigned value;
    switch (command) {
        case QUIT:
            close_session(cli);
            reply(cli, "");
            break;
        case GETTYPE: reply(cli, "PE-5300VI"); break;
        case GETSOFTVER: reply(cli, "V1.0.16"); break;
        case GETSLIT:
        case GETSLIP: reply(cli, "4"); break;
        case GETSAMPLE: reply(cli, "0"); break;
        case UD: reply(cli, "Not Supported!"); break;
        case GETSN: reply(cli, cli->serial); break;
        case SETSN:
            if (!argument || strlen(argument) != sizeof cli->serial - 1) return bad_argument(cli);
            if (cli->io.save_serial && !cli->io.save_serial(argument)) {
                reply(cli, "Storage Error");
                return false;
            }
            memcpy(cli->serial, argument, sizeof cli->serial);
            reply(cli, "");
            break;
        case SA:
            if (!parse_uint(argument, 8, &value) || !value) return bad_argument(cli);
            cli->gain = (uint8_t)value;
            cli->io.select_gain(cli->gain);
            reply(cli, "");
            break;
        case GA:
            numeric_line(cli, cli->gain);
            reply(cli, "");
            break;
        case GE:
            value = 0;
            if (argument && !parse_uint(argument, 200, &value)) return bad_argument(cli);
            for (unsigned i = 0; i < value; ++i) numeric_line(cli, cli->io.read_energy());
            reply(cli, "");
            break;
        case RESETDARK:
        case GETDARK:
            if (command == RESETDARK) cli->io.read_dark(cli->dark);
            for (unsigned index = 0; index < 8; ++index) numeric_line(cli, cli->dark[index]);
            reply(cli, "");
            break;
        case REZERO: {
            uint16_t reference;
            cli->io.read_reference(&reference, &cli->gain);
            numeric_line(cli, reference);
            numeric_line(cli, cli->gain);
            reply(cli, "");
            break;
        }
        case CURVE_GET:
        case CURVE_SET:
        case CURVE_SAVE:
            return curve_command(cli, command, argument);
        default:
            return false;
    }
    return true;
}

void pc_cli_rx(PcCli *cli, uint8_t byte)
{
    if (byte == '\r' || byte == '\n') {
        if (!(byte == '\n' && cli->after_cr)) {
            text(cli, "\r\n");
            cli->line[cli->length] = '\0';
            if (cli->bad_line) bad_argument(cli);
            else if (cli->length) dispatch(cli);
        }
        cli->length = 0;
        cli->bad_line = false;
        cli->after_cr = byte == '\r';
        return;
    }
    cli->after_cr = false;
    if (byte < ' ' || byte > '~' || cli->length == PC_CLI_MAX_LINE) {
        cli->bad_line = true;
        return;
    }
    if (!cli->bad_line) {
        cli->line[cli->length++] = (char)byte;
        cli->io.write(&cli->line[cli->length - 1u], 1);
    }
}

void pc_cli_measurement(const PcCli *cli, const PcMeasurement *measurement)
{
    text(cli, "wl=");
    digits(cli, measurement->curve.wavelength_nm, 0);
    text(cli, "\tT=");
    fixed(cli, measurement->transmittance_pct, 0, 1);
    text(cli, "\tA=");
    fixed(cli, measurement->absorbance, 0, 3);
    if (measurement->concentration_mode) {
        text(cli, "\tp=");
        const float multiplier = measurement->curve.multiplier;
        if (isfinite(multiplier) && multiplier >= 0 && multiplier <= 999 &&
            (float)(unsigned)multiplier == multiplier) digits(cli, (unsigned)multiplier, 0);
        else fixed(cli, multiplier, 0, 4);
        text(cli, "\t#=");
        digits(cli, measurement->slot, 0);
        text(cli, "\ta=");
        fixed(cli, measurement->curve.m, 3, 6);
        text(cli, "\tb=");
        fixed(cli, measurement->curve.k, 3, 6);
        text(cli, "\tC=");
        fixed(cli, measurement->concentration, 0, 4);
    } else {
        text(cli, "\t");
    }
    text(cli, "\r\n");
}
