/* Windows launcher for the bundled, application-local Python runtime. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

#define PATH_CAPACITY 32768

static wchar_t root[PATH_CAPACITY];
static wchar_t interpreter[PATH_CAPACITY];
static wchar_t command[PATH_CAPACITY];

static int show_error(const wchar_t *message)
{
    MessageBoxW(NULL, message, L"SATS Testbed", MB_ICONERROR | MB_OK);
    return 1;
}

int WINAPI wWinMain(HINSTANCE current, HINSTANCE previous, LPWSTR arguments, int show)
{
    (void)current;
    (void)previous;
    (void)show;

    DWORD length = GetModuleFileNameW(NULL, root, PATH_CAPACITY);
    if (length == 0 || length >= PATH_CAPACITY - 1)
        return show_error(L"Não foi possível localizar a pasta do SATS Testbed.");

    wchar_t *separator = wcsrchr(root, L'\\');
    if (!separator)
        return show_error(L"Não foi possível localizar a pasta do SATS Testbed.");
    *separator = L'\0';

    if (_snwprintf(interpreter, PATH_CAPACITY, L"%ls\\runtime\\pythonw.exe", root) < 0 ||
        _snwprintf(command, PATH_CAPACITY, L"\"%ls\" \"%ls\\sats_start.pyw\" %ls",
                   interpreter, root, arguments) < 0)
        return show_error(L"O caminho da pasta do SATS Testbed está muito longo.");

    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(interpreter, command, NULL, NULL, FALSE, 0, NULL, root,
                        &startup, &process))
        return show_error(L"Não foi possível iniciar o SATS Testbed. Extraia a pasta completa do ZIP e abra o executável novamente.");

    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
