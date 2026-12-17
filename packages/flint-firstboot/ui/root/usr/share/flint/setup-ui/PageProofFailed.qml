import QtQuick

Question {
    id: page
    title: Texts.failedTitle
    body: Texts.failedBody.arg(now.bootKeyboardName)
    nextText: Texts.failedRetry
    onNext: setup.retryCheck()
    otherText: Texts.failedOther
    onOther: setup.otherPassword()

    AidsNote { setup: page.setup }
}
