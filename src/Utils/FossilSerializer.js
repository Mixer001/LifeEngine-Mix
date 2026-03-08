function toUTF8Array(str) {
    // Function from stackoverflow, really nice
    var utf8 = [];
    for (var i=0; i < str.length; i++) {
        var charcode = str.charCodeAt(i);
        if (charcode < 0x80) utf8.push(charcode);
        else if (charcode < 0x800) {
            utf8.push(0xc0 | (charcode >> 6), 
                      0x80 | (charcode & 0x3f));
        }
        else if (charcode < 0xd800 || charcode >= 0xe000) {
            utf8.push(0xe0 | (charcode >> 12), 
                      0x80 | ((charcode>>6) & 0x3f), 
                      0x80 | (charcode & 0x3f));
        }
        // surrogate pair
        else {
            i++;
            // UTF-16 encodes 0x10000-0x10FFFF by
            // subtracting 0x10000 and splitting the
            // 20 bits of 0x0-0xFFFFF into two halves
            charcode = 0x10000 + (((charcode & 0x3ff)<<10)
                      | (str.charCodeAt(i) & 0x3ff));
            utf8.push(0xf0 | (charcode >>18), 
                      0x80 | ((charcode>>12) & 0x3f), 
                      0x80 | ((charcode>>6) & 0x3f), 
                      0x80 | (charcode & 0x3f));
        }
    }
    return utf8;
}

function type_id(cell) {
    switch (cell.state.name) {
        case "mouth":
            return 0;
        case "producer":
            return 1;
        case "mover":
            return 2;
        case "killer":
            return 3;
        case "armor":
            return 4;
        case "eye":
            switch (cell.direction) {
                case 0:
                    return 5;
                case 1:
                    return 6;
                case 2:
                    return 7;
                case 3:
                    return 8;
                default:
                    return -1;
            }
        default:
            return -1;
    }
}

class FossilSerializer {
    // The idea was to write in chunks for better performance, but race conditions made me quit it.
    // Performance isn't that bad anyways.
    constructor(chunk_size){
        this.stream = null;
        this.chunk = new Uint8Array(chunk_size);
        this.write_offset = 0;
    }

    async openStream(filename) {
        if (this.stream === null){
            try {
                const handle = await window.showSaveFilePicker({
                    suggestedName: filename + ".fssl",
                    types: [{
                        description: "Binary fossil record file",
                        accept: { "application/octet-stream": [".fssl"] }
                    }]
                });

                this.stream = await handle.createWritable();
                console.log("Stream opened");
                return true;
            } catch (err) {
                console.error("Failed to open stream:", err);
                return false;
            }
        } else {
            window.alert("Saving already in progress");
            return false;
        }
    }

    async closeStream(){
        if (this.stream === null) return;
        // await this.flushChunk();
        await this.stream.close();
        this.stream = null;
        console.log("Stream closed");
    }

    writeSpeciesAncestry(species, parent_name){
        if (this.stream === null) return;

        const name_utf8 = toUTF8Array(species.name);
        const ancestor_utf8 = toUTF8Array(parent_name);
        const num_bytes = 
            2 + // total bytes following these two bytes
            1 + // block type
            1 + name_utf8.length + // length of name + name
            1 + ancestor_utf8.length // length of ancestor name + ancestor name

        const bytes = new Uint8Array(num_bytes);
        let ind = 0;
        // number of following bytes belonging to this organism
        bytes[ind++] = ((num_bytes - 2) >> 8) % 256;
        bytes[ind++] = (num_bytes - 2) % 256;
        // block type (ancestry = 0x01)
        bytes[ind++] = 1
        // length of name
        bytes[ind++] = Math.min(name_utf8.length, 255);
        // name in utf-8
        for (let i = 0; i < Math.min(name_utf8.length, 255); i++){
            bytes[ind++] = name_utf8[i];
        }
        // length of ancestor name
        bytes[ind++] = Math.min(ancestor_utf8.length, 255);
        // ancestor name in utf-8
        for (let i = 0; i < Math.min(ancestor_utf8.length, 255); i++){
            bytes[ind++] = ancestor_utf8[i];
        }

        this.writeBytes(bytes);
        // console.log("Ancestry: " + species.name + " from " + parent_name + " (" + num_bytes + " B)");
    }

    writeSpeciesData(species){
        if (this.stream === null) return;

        const name_utf8 = toUTF8Array(species.name);
        const num_cells = species.anatomy.cells.length;
        const num_bytes = 
            2 + // total bytes following these two bytes
            1 + // block type
            1 + name_utf8.length + // length of name + name
            4 + // creation timestamp
            4 + // extinction timestamp
            3*num_cells; // anatomy data (cell row 1B, cell col 1B, cell type 1B)

        const bytes = new Uint8Array(num_bytes);
        let ind = 0;
        // number of following bytes belonging to this organism
        bytes[ind++] = ((num_bytes - 2) >> 8) % 256;
        bytes[ind++] = (num_bytes - 2) % 256;
        // block type (data = 0x02)
        bytes[ind++] = 2
        // length of name
        bytes[ind++] = Math.min(name_utf8.length, 255);
        // name in utf-8
        for (let i = 0; i < Math.min(name_utf8.length, 255); i++){
            bytes[ind++] = name_utf8[i];
        }
        // birth timestamp
        bytes[ind++] = (species.start_tick >> 24) % 256;
        bytes[ind++] = (species.start_tick >> 16) % 256;
        bytes[ind++] = (species.start_tick >> 8) % 256;
        bytes[ind++] = species.start_tick % 256;
        // extinction timestamp
        const end_tick = species.end_tick + 1;
        bytes[ind++] = (end_tick >> 24) % 256;
        bytes[ind++] = (end_tick >> 16) % 256;
        bytes[ind++] = (end_tick >> 8) % 256;
        bytes[ind++] = end_tick % 256;
        // anatomy data
        for (let i = 0; i < num_cells; i++){
            bytes[ind++] = species.anatomy.cells[i].loc_row;
            bytes[ind++] = species.anatomy.cells[i].loc_col;
            bytes[ind++] = type_id(species.anatomy.cells[i]);
        }

        this.writeBytes(bytes);
        // console.log("Data: " + species.name + " (" + num_bytes + " B)");
    }

    async writeBytes(bytes){
        try {
            await this.stream.write(bytes);
            return true;
        } catch (err) {
            console.error("Write error:", err)
            return false;
        }
    }

    // This function suffers from race conditions on chunk flush, leading to data corruption
    // UNUSED until fixed or ditched completely
    async writeBytesBroken(bytes){
        const num_bytes = bytes.length;
        let written_bytes = 0;
        do {
            const free_space = this.chunk.length - this.write_offset;
            if (free_space >= num_bytes - written_bytes){
                this.chunk.set(bytes.subarray(written_bytes, num_bytes), this.write_offset);
                this.write_offset += num_bytes - written_bytes;
                written_bytes = num_bytes;
            } else {
                if (free_space > 0) {
                    this.chunk.set(bytes.subarray(written_bytes, written_bytes + free_space), this.write_offset);
                    this.write_offset += free_space;
                    written_bytes += free_space;
                }
                await this.flushChunk();
            }
        } while (written_bytes < num_bytes);
    }

    // UNUSED due to the problem with the entire chunks system
    async flushChunk(){
        if (this.write_offset == 0 || this.stream === null) return;

        await this.stream.write(this.chunk.subarray(0, this.write_offset));

        this.write_offset = 0;

        console.log("Data chunk flushed");
    }
};

module.exports = FossilSerializer;