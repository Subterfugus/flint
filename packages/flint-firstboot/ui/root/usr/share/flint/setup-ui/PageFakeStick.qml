import QtQuick

Question {
    title: Texts.fakeTitle
    body: Texts.fakeBody.arg(now.gigabytes)
    nextText: Texts.fakeButton
    onNext: setup.fakeStickRead()
}
