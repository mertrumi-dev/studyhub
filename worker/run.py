"""Worker artık iş yapmaz (Kaan, 24 Ekim 2026: "LMS ve maile bağlantı tamamen kalksın; sadece ders programı ve kaçta yapacağım olsun").
LMS taraması, mail okuma, özet/konu anlatımı/soru üretimi kaldırıldı. VDS'teki StudyhubWorker servisi `python -m worker.run`
çalıştırmaya devam ettiği için bu modül kapanmadan bekler (hemen çıksaydı NSSM onu durmadan yeniden başlatırdı).
Servisi tamamen kaldırmak için VDS'te: nssm remove StudyhubWorker confirm"""
import sys, time, logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("worker")


def once():
    log.info("worker kapalı: LMS/mail senkronu 24 Ekim 2026'da kaldırıldı, yapılacak iş yok")


def loop():
    once()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "once":
        once()
    else:
        loop()
