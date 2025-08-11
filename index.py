import traceback
from langchain_groq   import ChatGroq
from langchain.schema import HumanMessage
from pydantic import SecretStr


def main():
    # Prepara callback para imprimir tokens en consola al recibirlos

    try:
        llm = ChatGroq(
            model="deepseek-r1-distill-llama-70b",
            streaming=True,
            temperature=0.7,
            api_key=SecretStr(
                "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"
            ),
        )

        messages = [HumanMessage(content="Hola, ¿cómo estás?")]

        for chunk in llm.stream(messages):
            print(chunk.content, end="", flush=True)
    except:
        traceback.print_exc()


if __name__ == "__main__":
    main()
