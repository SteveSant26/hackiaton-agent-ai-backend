import traceback
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage
from langchain.callbacks.streaming_stdout import StreamingStdOutCallbackHandler
from pydantic import SecretStr


def main():
    # Prepara callback para imprimir tokens en consola al recibirlos

    try:
        llm = ChatOpenAI(
            model="gpt-5-mini",
            streaming=True,
            temperature=0.7,
            api_key=SecretStr(
                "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"
            ),
        )

        messages = [HumanMessage(content="Hola, ¿cómo estás?")]

        for response in llm.stream(messages):
            print("\nRespuesta parcial:")
            print(response.content)
    except:
        traceback.print_exc()


if __name__ == "__main__":
    main()
