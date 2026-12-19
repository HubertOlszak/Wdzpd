# Persony użytkowników platformy wolontariatu

Zofia i Marek to **persony hipotetyczne**, stworzone na podstawie [założeń projektu](za%C5%82o%C5%BCenia.md) i [szablonu person z laboratorium WDZPD](https://github.com/collegiumwitelona/INF-s5-WDZPD-wprowadzenie-do-zarzadzania-projektami-deweloperskimi-template/blob/main/lab/templates/01-personas-template.md). Biografie, cytaty i scenariusze są fikcyjne. Persony służą jako punkt odniesienia przy tworzeniu user stories i makiet. Ich potrzeby warto zweryfikować w rozmowach z wolontariuszami i organizatorami.

## Zofia Mazur – wolontariuszka

> „Chcę znaleźć coś blisko domu i wiedzieć, czy mogę już zaplanować sobotę.”

### O osobie

Zofia ma 21 lat, mieszka w Legnicy i studiuje pedagogikę na drugim roku. Łączy studia z pracą dorywczą, więc szuka pojedynczych akcji, w których może wziąć udział między zajęciami i zmianami. Interesuje ją pomoc lokalna, zwłaszcza inicjatywy edukacyjne i ekologiczne.

### Kontekst techniczny

Na co dzień korzysta ze smartfona z Androidem, często w drodze i przez Internet mobilny. Używa Map Google, Gmaila i grup na Facebooku. Sprawnie wypełnia krótkie formularze i korzysta z map, a dokumenty na uczelnię porządkuje na laptopie. Wyszukując akcje, zwykle wpisuje miasto ręcznie, bo nie zawsze chce udostępniać swoją lokalizację.

### Cele i motywacje

- **Główny cel** – pomagać w swojej okolicy i zdobywać doświadczenie w pracy z ludźmi, godząc wolontariat ze studiami i pracą.
- **Cel w aplikacji** – znaleźć akcję w dogodnym terminie, sprawdzić dojazd, znać wynik zgłoszenia i mieć dostęp do potwierdzenia przepracowanych godzin.
- **Motywacja** – widoczny efekt wspólnej pracy i możliwość udokumentowania swojego zaangażowania na uczelni.

### Frustracje i problemy

- Ogłoszenia są rozproszone po grupach. Często trudno szybko ustalić miejsce zbiórki, czas trwania i dostępność miejsc.
- Zapis w komentarzu lub wiadomości prywatnej nie daje pewności, czy organizator go przyjął. Ręczne dopytywanie utrudnia zaplanowanie dnia.
- Po akcji musi przypominać się w sprawie zaświadczenia i samodzielnie pilnować liczby godzin.

### Scenariusz użycia

1. Wieczorem na telefonie Zofia ustawia filtry „Legnica”, „ekologia” i najbliższa sobota. Sprawdza na liście termin akcji **Sprzątanie Parku Miejskiego w Legnicy** (10:00–13:00), a na mapie lokalizację zbiórki i dojazd.
2. Loguje się i zgłasza udział. Wszystkie 20 miejsc jest zajętych przez zatwierdzonych uczestników, więc jej zgłoszenie trafia na listę rezerwową. Status informuje ją, że udział jeszcze nie jest potwierdzony.
3. Gdy zatwierdzony uczestnik się wycofuje, system automatycznie awansuje Zofię jako pierwszą osobę w kolejce i powiadamia ją o zmianie. W tym scenariuszu Zofia czeka na decyzję Marka. Dopiero po powiadomieniu o zatwierdzeniu zgłoszenia planuje udział.
4. W sobotę Zofia pracuje od 10:00 do 12:30 i zgłasza Markowi wcześniejsze wyjście. Po akcji widzi w historii **2 godz. 30 min** i pobiera z profilu wystawione przez Marka potwierdzenie PDF z kodem QR.

### Kluczowe funkcje

- Lista i mapa ze wspólnymi filtrami terminu, rodzaju wolontariatu i lokalizacji oraz szczegółami miejsca zbiórki.
- Zapis na akcję, lista rezerwowa i czytelny status zgłoszenia. Powiadomienia o awansie, decyzji organizatora oraz zmianie terminu lub miejsca.
- Historia udziału z sumą godzin oraz pobieranie potwierdzenia PDF z kodem QR.

## Marek Lis – organizator akcji

> „Przed zbiórką chcę wiedzieć, kto przyjdzie, a po akcji rozliczyć obecność i godziny w jednym miejscu.”

### O osobie

Marek ma 38 lat, mieszka w Legnicy i koordynuje akcje lokalnego stowarzyszenia, które ma zatwierdzony profil na platformie. Organizuje weekendowe działania sąsiedzkie i dobiera liczbę uczestników do zapasu sprzętu. Po wydarzeniu rozlicza pracę zespołu i wystawia wolontariuszom potwierdzenia udziału.

### Kontekst techniczny

Na laptopie z Windowsem korzysta z poczty, Arkuszy Google i kalendarza. Sprawnie prowadzi listy w arkuszu, a nowych narzędzi uczy się w trakcie pracy. W terenie zagląda do listy uczestników na telefonie, a obecność i godziny uzupełnia po akcji na laptopie.

### Cele i motywacje

- **Główny cel** – przeprowadzać lokalne akcje w obsadzie dostosowanej do sprzętu oraz rzetelnie wykazywać pracę wolontariuszy.
- **Cel w aplikacji** – opublikować akcję z limitem miejsc, rozpatrzyć zgłoszenia i po wydarzeniu wystawić potwierdzenia na podstawie faktycznej obecności i godzin.
- **Motywacja** – mniej ręcznego przepisywania danych i sprawna obsługa osób, które chcą wracać na kolejne akcje.

### Frustracje i problemy

- Zgłoszenia z poczty i komunikatorów łatwo przeoczyć lub wpisać podwójnie do arkusza. Przy rezygnacji trudno szybko ustalić, kto czeka najdłużej.
- Lista zapisanych rozmija się z obecnością na miejscu. Wcześniejsze wyjścia giną w notatkach, co utrudnia rozliczanie godzin.
- Ręczne przepisywanie nazwisk, dat i godzin do zaświadczeń zajmuje czas i sprzyja pomyłkom.

### Scenariusz użycia

1. Marek publikuje **Sprzątanie Parku Miejskiego w Legnicy** na sobotę 10:00–13:00. Podaje miejsce zbiórki i limit 20 uczestników, dopasowany do dostępnego sprzętu. Zatwierdza zgłoszenia, aż zapełni limit.
2. Po wycofaniu się jednej z zatwierdzonych osób system awansuje Zofię, która jest pierwsza na liście rezerwowej. Marek widzi w panelu zwolnione miejsce i zgłoszenie Zofii, zatwierdza jej udział, a system wysyła jej decyzję.
3. Po akcji Marek oznacza obecność zatwierdzonych uczestników. Zofię oznacza jako obecną i koryguje domyślne 3 godz. na **2 godz. 30 min**, zgodnie z jej wcześniejszym wyjściem.
4. Marek wystawia Zofii potwierdzenie udziału. System generuje PDF z liczbą godzin i kodem QR do weryfikacji. Zofia dostaje powiadomienie i może pobrać dokument w profilu.

### Kluczowe funkcje

- Publikacja akcji z terminem, miejscem zbiórki i limitem zatwierdzonych uczestników.
- Wspólny widok zgłoszeń i listy rezerwowej, automatyczny awans według kolejności oraz zatwierdzanie lub odrzucanie zgłoszeń z powiadomieniem wolontariusza.
- Oznaczanie obecności, korekta liczby godzin i wystawianie potwierdzeń PDF z kodem QR.

## Założenie wspólnego scenariusza

Przyjęto wariant, w którym automatyczny awans z listy rezerwowej prowadzi do decyzji organizatora. To wybór na potrzeby przykładu. Docelową regułę wskazano jako otwartą w [event stormingu](event-storming.md#gor%C4%85ce-punkty), a jej ustalenie wiąże się z zadaniami [#18](https://github.com/HubertOlszak/Wdzpd/issues/18) i [#19](https://github.com/HubertOlszak/Wdzpd/issues/19).
