import QtQuick

Question {
    id: page
    title: Texts.countryTitle
    body: Texts.countryBody
    fills: true
    start: list.start
    nextEnabled: list.hit
    onNext: setup.chooseCountry(list.chosen)

    ChoiceList {
        id: list
        label: page.title
        choices: page.setup.countries()
        Component.onCompleted: chosen = page.now.country
        onAccepted: page.goOn()
    }
}
