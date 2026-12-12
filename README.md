# pygdo-macro

Ein persönliches Kürzel führt bis zu 20 gespeicherte Dog-Befehle der Reihe nach aus. Beispiel mit zwei vorhandenen Mira-Methoden:

~~~text
$macro.load morning
$macro.add mira.teams
$macro.add mira.team $1
$macro.preview
$macro.save
$morning "Team Chico"
~~~

Der letzte Aufruf übergibt den zusammenhängenden Text als erstes Argument. Für die Suche nach dem Team Chico wäre der Aufruf entsprechend `$morning Chico`. Verwende das Befehlspräfix des jeweiligen Chats.

## Bearbeiten

Ein Bearbeitungsslot gehört zum effektiven Dog-Benutzer. Verknüpfte Konten und Connectoren verwenden den Slot derselben Dog-Instanz gemeinsam. Ein erneutes Laden desselben Namens setzt den Entwurf fort. Beim Wechsel eines ungesicherten Entwurfs fordert Dog zum Speichern oder Verwerfen auf. Die gespeicherte Version bleibt bis zum Speichern aufrufbar.

| Befehl | Wirkung |
| --- | --- |
| macro.load NAME | Vorhandene Definition laden oder leer beginnen |
| macro.add BEFEHL ARGUMENTE | Einen installierten Befehl mit Positionsargumenten anhängen |
| macro.preview | Entwurf mit nummerierten Schritten privat anzeigen |
| macro.save / macro.discard | Entwurf speichern bzw. verwerfen und Slot schließen |
| macro.list / macro.show NAME | Eigene Namen bzw. gespeicherte Schritte privat anzeigen |
| macro.visible NAME 0 oder 1 | Einsicht für andere erlauben (anfangs 0) |
| macro.show NAME BESITZER-ID | Sichtbare Definition eines anderen Dog-Benutzers ansehen |
| macro.enabled NAME 0 oder 1 | Eigenen Aufruf deaktivieren oder aktivieren (anfangs 1) |
| macro.del NAME | Eigene gespeicherte Definition löschen |

## Ausführung und Grenzen

Echte Dog-Befehle haben beim Laden und beim Aufruf Vorrang. Die Vorschau bleibt bei einem späteren Namenskonflikt über `macro.show` erreichbar. Definitionen und Entwürfe liegen in der GDO-Datenbank. Die Befehlssuche greift ausschließlich über die aktuelle GDO-Verbindung darauf zu. Dog sendet Editorantworten privat über den verwendeten Connector. Eine in einer Gruppe eingegebene Befehlszeile ist dort bereits sichtbar.

Jeder Schritt speichert den Zielnamen und getrennte Positionsargumente. Ein Platzhalter wie `$1` belegt einen ganzen Argumentplatz. Platzhalter werden vor Schritt eins auf Vollständigkeit geprüft. Der Runner löst den Zielbefehl bei jedem Schritt neu auf und prüft die Berechtigungen im aktuellen Benutzer- und Kanalkontext. Der Zielbefehl bestimmt die Ausgabe. Bei einem erkannten Fehler endet die Folge. Erfolgreich ausgeführte Schritte bleiben wirksam. Nach einer unterbrochenen Zustellung kann der zuletzt begonnene Schritt bereits gewirkt haben.

Diese erste Fassung unterstützt Positionsargumente und gewöhnliche Dog-Befehle. Makroverschachtelung, Zeitplanung und Ereignistrigger sind außerhalb des Umfangs. Fehler, die ein Zielbefehl ausschließlich als gewöhnlichen Erfolgstext meldet, kann Dog nicht automatisch klassifizieren.

## Installation und Umstieg von SQLite

Die Modulklassen registrieren die InnoDB-Tabellen `gdo_macro` (Benutzer und Name) und `gdo_macrodraft` (ein Slot pro Benutzer). Beide sind über die Benutzer-ID mit `gdo_user` verknüpft. Beim Löschen eines Benutzers entfallen auch seine Makros und Entwürfe. Der Editor sperrt beim Schreiben die Benutzerzeile und speichert Änderungen atomar. Die normale Befehlssuche braucht keine Rechte für die frühere SQLite-Datei.

### Neue Installation

Das Modul unter `gdo/macro` bereitstellen und im PyGDO-Stamm mit `./gdo_adm.sh install --strict macro` installieren. Ohne Altbestand ist kein Import nötig.

### Vorhandener Bestand

1. Im Wartungsfenster die Verarbeitung durch Web und Dog pausieren. Die GDO-Datenbank und den vollständigen SQLite-Bestand sichern. Sicherstellen, dass Quelle und Ziel dieselbe Instanz mit denselben Benutzer-IDs sind.
2. Den neuen Modulstand bereitstellen und die Tabellen im PyGDO-Stamm mit `./gdo_adm.sh install --reinstall --strict macro` anlegen. Dabei wird das Modul aktiviert. Ein allgemeines Schema-Update überträgt keine SQLite-Daten.
3. Als lokaler Administrator mit Leserecht für `protected/macro/macros.sqlite` zunächst ohne Schreibzugriff auf die Zieldaten prüfen. Nur bei passenden Anzahlen übernehmen und anschließend nochmals vergleichen.

~~~sh
python3 -m gdo.macro.migrate_sqlite
python3 -m gdo.macro.migrate_sqlite --apply
python3 -m gdo.macro.migrate_sqlite
~~~

Der erste Aufruf meldet `ready` bei leerem Ziel und gültigen Quelldaten. Nach Übernahme muss der Vergleich `unchanged` ergeben. Die Quelldatei wird nur lesend geöffnet. Ungültige Datensätze, fehlende Benutzer oder ein abweichender Zielbestand stoppen den Import. Es gibt keine automatische Zusammenführung. Vor dem Commit vergleicht der Import beide Tabellen einschließlich der Flags mit der Quelle. Bei einem Fehler den Bestand prüfen und die Dienste bis zur Klärung pausiert lassen. Der alte Code kann vor Wiederaufnahme des Betriebs mit der unveränderten SQLite-Datei wiederhergestellt werden. Nach neuen Schreibvorgängen in GDO ist ein separater Datenabgleich erforderlich.

4. Web und Dog mit demselben Modulstand starten. In beiden unter ihren jeweiligen Betriebssystemkonten einen unbekannten Befehl prüfen. Anschließend ein Testmakro und den abweichenden offenen Entwurf getrennt prüfen. Das alte Verzeichnis muss dafür nicht freigegeben werden.

## Tests

Im Modulverzeichnis mit dem Python-Umfeld des PyGDO-Checkouts ausführen.

~~~sh
PYTHONPATH=/pfad/zu/pygdo python3 -m unittest discover -s tests -v
~~~

Die Tests verwenden eine temporäre MariaDB über einen privaten Unix-Socket ohne Netzwerk und ohne Instanzkonfiguration. Dazu werden `mariadb-install-db` und `mariadbd` benötigt. Fehlen sie, wird die Testsuite übersprungen. Die Tests prüfen die Tabellen über den PyGDO-Installer, zwei Verbindungen, die Dog-Verarbeitung mit simulierter Zustellung, Besitzertrennung, Löschweitergabe, Import und Rollback. Der Live-Test mit getrennten Unix-Konten steht separat an.
