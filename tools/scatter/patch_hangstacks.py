"""Extend the stall sampler to walk every thread once a stall has become a hang.

Applied by script rather than by editor edit because engine.cpp uses CRLF and exact-match edits kept failing
against LF anchors. This normalises for matching and writes back with the file's original line ending, and it
is all-or-nothing: if any anchor is missing it writes nothing, so a partial edit cannot leave the file broken.

Why the change. The 07:00 failure was an AppHangB1 -- no exception, so no handler ran, and no device loss, so
Aftermath wrote no dump. The only evidence was the frame thread blocked in SyncFrameLatency, which waits for an
earlier frame to signal completion. That names the victim and not the culprit: it cannot say which thread failed
to signal. The submission and presenter threads can, and nothing currently captures them.
"""

from pathlib import Path

TARGET = Path(r"c:\rtxgames\Vibe-Reverse-Engineering\openmw\apps\openmw\engine.cpp")

EDITS = [
    # 1. tlhelp32 for the thread snapshot.
    ("include", "#include <dbghelp.h>", "#include <dbghelp.h>\n#include <tlhelp32.h>"),

    # 2. Second threshold on the constructor.
    ("ctor",
     "        explicit StallSampler(double thresholdMs)\n"
     "            : mThresholdMs(thresholdMs)\n",
     "        StallSampler(double thresholdMs, double hangThresholdMs)\n"
     "            : mThresholdMs(thresholdMs)\n"
     "            , mHangThresholdMs(hangThresholdMs)\n"),

    # 3. Say so at startup, so a log makes clear which thresholds were armed.
    ("ctor-log",
     '                             << " ms (OPENMW_REMIX_STALL_STACK_MS=0 to disable)";\n',
     '                             << " ms (OPENMW_REMIX_STALL_STACK_MS=0 to disable)";\n'
     '            if (mHangThresholdMs > 0.0)\n'
     '                Log(Debug::Info) << "Remix: capturing every thread\'s stack for any frame over "\n'
     '                                 << mHangThresholdMs << " ms (OPENMW_REMIX_HANG_STACK_MS)";\n'),

    # 4. Thread cap beside the frame cap.
    ("thread-cap",
     "        static constexpr std::size_t kMaxFrames = 192;\n",
     "        static constexpr std::size_t kMaxFrames = 192;\n"
     "        /// Enough for every thread this process runs, without turning one hang into a thousand lines.\n"
     "        static constexpr std::size_t kMaxThreads = 48;\n"),

    # 5. Hand the hang path the elapsed time, and only fire it well past an ordinary stall.
    ("run",
     "                mFrames.clear();\n"
     "                if (capture())\n"
     "                {\n"
     "                    reported = beat;\n"
     "                    report(nowMs() - beat, process);\n"
     "                }\n",
     "                mFrames.clear();\n"
     "                const double stalledMs = nowMs() - beat;\n"
     "                if (capture())\n"
     "                {\n"
     "                    reported = beat;\n"
     "                    report(stalledMs, process);\n"
     "                    // Long enough to be a hang rather than a slow frame, and the frame thread's own\n"
     "                    // stack cannot say which other thread stopped making progress.\n"
     "                    if (mHangThresholdMs > 0.0 && stalledMs >= mHangThresholdMs)\n"
     "                        captureOtherThreads(process);\n"
     "                }\n"),

    # 6. Generalise the unwind so it serves any thread, and add the all-thread pass.
    ("capture",
     "        bool capture()\n"
     "        {\n"
     "            if (::SuspendThread(mThread) == static_cast<DWORD>(-1))\n"
     "                return false;\n",
     "        bool capture() { return captureThread(mThread, mFrames); }\n"
     "\n"
     "        /// Suspend one thread, unwind it, resume it.\n"
     "        ///\n"
     "        /// Parameterised on the thread and its buffer so the same unwinding serves the frame thread and,\n"
     "        /// on a hang, every other thread. Never suspends more than one at a time, and resolves no names\n"
     "        /// while one is suspended -- see the note above about the DbgHelp lock.\n"
     "        bool captureThread(HANDLE thread, std::vector<DWORD64>& out)\n"
     "        {\n"
     "            if (thread == nullptr || ::SuspendThread(thread) == static_cast<DWORD>(-1))\n"
     "                return false;\n"),
    ("capture-body-1", "            const bool haveContext = ::GetThreadContext(mThread, &context) != FALSE;",
     "            const bool haveContext = ::GetThreadContext(thread, &context) != FALSE;"),
    ("capture-body-2",
     "                while (mFrames.size() < kMaxFrames\n"
     "                    && ::StackWalk64(IMAGE_FILE_MACHINE_AMD64, ::GetCurrentProcess(), mThread, &frame,\n",
     "                while (out.size() < kMaxFrames\n"
     "                    && ::StackWalk64(IMAGE_FILE_MACHINE_AMD64, ::GetCurrentProcess(), thread, &frame,\n"),
    ("capture-body-3",
     "                    mFrames.push_back(frame.AddrPC.Offset);\n"
     "                }\n"
     "            }\n"
     "\n"
     "            ::ResumeThread(mThread);\n"
     "            return haveContext && !mFrames.empty();\n"
     "        }\n",
     "                    out.push_back(frame.AddrPC.Offset);\n"
     "                }\n"
     "            }\n"
     "\n"
     "            ::ResumeThread(thread);\n"
     "            return haveContext && !out.empty();\n"
     "        }\n"
     "\n"
     "        /// Every other thread's stack, once, when a stall has lasted long enough to be a hang.\n"
     "        ///\n"
     "        /// A wait in SyncFrameLatency says an earlier frame never signalled its completion; it cannot say\n"
     "        /// which thread failed to signal it. That answer is on the submission and presenter threads. An\n"
     "        /// AppHangB1 leaves nothing else to read -- no exception was raised so no handler ran, and no\n"
     "        /// device was lost so Aftermath wrote no dump.\n"
     "        ///\n"
     "        /// Behind a far higher threshold than an ordinary stall, because walking every thread is much more\n"
     "        /// intrusive than walking one: any thread suspended here may hold the loader lock. Several seconds\n"
     "        /// in, the process is already lost and the trade is worth it; at 300 ms it would not be.\n"
     "        void captureOtherThreads(HANDLE process)\n"
     "        {\n"
     "            const HANDLE snapshot = ::CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);\n"
     "            if (snapshot == INVALID_HANDLE_VALUE)\n"
     "                return;\n"
     "\n"
     "            const DWORD pid = ::GetCurrentProcessId();\n"
     "            const DWORD self = ::GetCurrentThreadId();\n"
     "            std::vector<std::pair<DWORD, std::vector<DWORD64>>> captured;\n"
     "            THREADENTRY32 entry{};\n"
     "            entry.dwSize = sizeof(entry);\n"
     "            if (::Thread32First(snapshot, &entry))\n"
     "            {\n"
     "                do\n"
     "                {\n"
     "                    // Skipping this watcher matters: suspending it would suspend the only thread left\n"
     "                    // that can resume anything.\n"
     "                    if (entry.th32OwnerProcessID != pid || entry.th32ThreadID == self)\n"
     "                        continue;\n"
     "                    if (captured.size() >= kMaxThreads)\n"
     "                        break;\n"
     "                    const HANDLE thread = ::OpenThread(\n"
     "                        THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE,\n"
     "                        entry.th32ThreadID);\n"
     "                    if (thread == nullptr)\n"
     "                        continue;\n"
     "                    std::vector<DWORD64> frames;\n"
     "                    frames.reserve(kMaxFrames);\n"
     "                    if (captureThread(thread, frames))\n"
     "                        captured.emplace_back(entry.th32ThreadID, std::move(frames));\n"
     "                    ::CloseHandle(thread);\n"
     "                } while (::Thread32Next(snapshot, &entry));\n"
     "            }\n"
     "            ::CloseHandle(snapshot);\n"
     "\n"
     "            // Everything is resumed by now, so naming frames is safe.\n"
     "            Log(Debug::Warning) << \"Remix hang: stacks for \" << captured.size()\n"
     "                                << \" other thread(s), innermost first:\";\n"
     "            for (const auto& walked : captured)\n"
     "            {\n"
     "                Log(Debug::Warning) << \"  --- thread \" << walked.first;\n"
     "                resolve(walked.second, process);\n"
     "            }\n"
     "        }\n"),

    # 7. Split naming out of reporting so both paths share it.
    ("report",
     "        void report(double stalledMs, HANDLE process)\n"
     "        {\n"
     "            // One line per frame rather than one long line, because these are read by eye and a\n"
     "            // forty-deep stack on one line is unreadable.\n"
     "            Log(Debug::Warning) << \"Remix stall stack: frame thread has been busy for \" << stalledMs\n"
     "                                << \" ms; innermost first:\";\n",
     "        void report(double stalledMs, HANDLE process)\n"
     "        {\n"
     "            Log(Debug::Warning) << \"Remix stall stack: frame thread has been busy for \" << stalledMs\n"
     "                                << \" ms; innermost first:\";\n"
     "            resolve(mFrames, process);\n"
     "        }\n"
     "\n"
     "        /// One line per frame rather than one long line, because these are read by eye and a forty-deep\n"
     "        /// stack on one line is unreadable.\n"
     "        void resolve(const std::vector<DWORD64>& frames, HANDLE process)\n"
     "        {\n"),
    ("report-body-1", "            for (std::size_t i = 0; i < mFrames.size(); ++i)",
     "            for (std::size_t i = 0; i < frames.size(); ++i)"),
    ("report-body-2", "                const DWORD64 address = mFrames[i];",
     "                const DWORD64 address = frames[i];"),

    # 8. The member itself.
    ("member",
     "        double mThresholdMs = 0.0;\n        HANDLE mThread = nullptr;\n",
     "        double mThresholdMs = 0.0;\n"
     "        /// Ordinary stalls report the frame thread alone; past this, every thread is walked. See\n"
     "        /// captureOtherThreads for why the two thresholds sit so far apart.\n"
     "        double mHangThresholdMs = 0.0;\n"
     "        HANDLE mThread = nullptr;\n"),

    # 9. Plumb the new threshold in.
    ("factory",
     "        static const double thresholdMs = envDouble(\"OPENMW_REMIX_STALL_STACK_MS\", 0.0);\n"
     "        if (thresholdMs <= 0.0)\n"
     "            return nullptr;\n"
     "\n"
     "        static StallSampler sampler(thresholdMs);\n",
     "        static const double thresholdMs = envDouble(\"OPENMW_REMIX_STALL_STACK_MS\", 0.0);\n"
     "        if (thresholdMs <= 0.0)\n"
     "            return nullptr;\n"
     "\n"
     "        // Defaulted rather than opt-in: once stall stacks are armed at all, a stall that never ends is\n"
     "        // exactly the case worth capturing, and it is the one an ordinary stall stack cannot explain.\n"
     "        static const double hangThresholdMs = envDouble(\"OPENMW_REMIX_HANG_STACK_MS\", 4000.0);\n"
     "        static StallSampler sampler(thresholdMs, hangThresholdMs);\n"),
]


def main():
    raw = TARGET.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8").replace("\r\n", "\n")

    missing = []
    for name, old, _ in EDITS:
        count = text.count(old)
        if count != 1:
            missing.append(f"{name}: found {count} times, expected 1")
    if missing:
        print("refusing to write, anchors are not unique:")
        for m in missing:
            print(f"  {m}")
        return 1

    for name, old, new in EDITS:
        text = text.replace(old, new, 1)
        print(f"  applied {name}")

    TARGET.write_bytes(text.replace("\n", newline).encode("utf-8"))
    print(f"\nwrote {TARGET.name} ({len(text):,} chars, newline={newline!r})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
