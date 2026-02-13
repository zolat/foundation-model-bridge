import Foundation

@main
struct AFMBWorkerMain {
    static func main() async {
        let writer = StdoutWriter()
        let server = JSONRPCServer(provider: ProviderFactory.makeProvider(), writer: writer)

        while let line = readLine(strippingNewline: true) {
            await server.processLine(line)
        }
    }
}
