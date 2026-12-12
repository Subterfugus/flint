import QtQuick
import QtQuick.Layouts

Question {
    id: page
    title: Texts.placeTitle
    body: Texts.placeBody
    fills: true
    property string country: now.country
    property string countryName: now.countryName
    property bool changing: country === ""
    readonly property var places: country !== "" ? setup.zones(country) : []
    start: changing ? countries.start : places.length > 1 ? zones.start : null
    nextText: changing ? Texts.placeKeep : Texts.next
    nextEnabled: changing ? countries.hit : zone !== ""
    readonly property string zone: places.length === 1 ? places[0].code : zones.hit ? zones.chosen : ""

    function takeCountry() {
        const found = countries.choices.find(c => c.code === countries.chosen)
        if (!found)
            return
        country = found.code
        countryName = found.name
        changing = false
        begin()
    }
    onPlacesChanged: zones.chosen = places.some(z => z.code === now.timezone) ? now.timezone
                                  : places.length > 0 ? places[0].code : ""
    onNext: changing ? takeCountry() : setup.setPlace(country, zone)

    RowLayout {
        visible: !page.changing
        Layout.fillWidth: true
        spacing: 20
        Words {
            text: page.countryName
            font.pixelSize: Math.round(Theme.normal * 1.3)
            font.weight: Font.DemiBold
        }
        AppButton {
            text: Texts.placeChange
            onClicked: {
                countries.chosen = page.country
                page.changing = true
                page.begin()
            }
        }
    }
    ChoiceList {
        id: countries
        visible: page.changing
        label: Texts.countryTitle
        choices: page.setup.countries()
        onAccepted: page.goOn()
    }
    Words {
        visible: !page.changing && page.places.length === 1
        text: page.places.length === 1 ? Texts.placeOneZone.arg(page.places[0].name) : ""
    }
    Words {
        visible: zones.visible
        text: Texts.placeZones
    }
    ChoiceList {
        id: zones
        visible: !page.changing && page.places.length > 1
        label: Texts.placeZones
        choices: page.places
        onAccepted: page.goOn()
    }
    Words {
        visible: !page.changing
        text: Texts.placeExample.arg(page.country !== "" ? page.setup.example(page.country) : "")
        color: Theme.dim
    }
    Item {
        visible: !zones.visible && !countries.visible
        Layout.fillHeight: true
    }
}
