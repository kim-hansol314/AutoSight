"""AutoSight — passcode + PC 등록 버전 (AutoSight_pclock.exe). Gist에 등록된 PC에서만 실행된다."""
import main

if __name__ == "__main__":
    main.main(require_passcode=True, pc_lock=True)
