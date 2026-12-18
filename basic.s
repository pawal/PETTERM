;#######################################################################
; BASIC Program Save/Load Routines
;#######################################################################

;-----------------------------------------------------------------------
; Program I/O subroutine
SAVELOAD SUBROUTINE
	LDA	#1
	CMP	LOADB
	BEQ	.bload
	LDA	#1
	CMP	SAVEB
	BEQ	.bjmp
	RTS
.bjmp
	JMP	.bsave
.bload
	LDA	#0
	STA	LOADB	; Clear BASIC load flag

	JSR	CLRSCR

	LDX	#0
	LDY	#0
	JSR	GOTOXY

	LDA	#<L_PROMPT
	LDY	#>L_PROMPT
	JSR	PRINTSTR

.keys
	LDA	KBDNEW
	BEQ	.keys		; wait for keypress
	LDA	#$0
	STA	KBDNEW		; reset keypress flag

	JSR	CLRSCR

	LDX	#0
	LDY	#0
	JSR	GOTOXY

	LDA	#<L_WAIT
	LDY	#>L_WAIT
	JSR	PRINTSTR

	LDX	#0
	LDY	#2
	JSR	GOTOXY

	; Always load at the start of BASIC. The file's own load
	; address (its first 2 data bytes) is skipped.
	LDA	#<SOB
	STA	PTRLO
	LDA	#>SOB
	STA	PTRHI

	JSR	XINITRX		; ask the sender to start
	JSR	XRECV		; receive first block of data
	LDX	XFINAL
	BNE	.lempty		; EOT before any data
	LDX	#4		; skip the 2-byte load address

.lloop				; Load BASIC loop
	; Stop before we overwrite PETTERM itself.
	; shortcut: the padding of the last block counts too, so a program
	; ending less than 128 bytes below MYORG is refused.
	LDA	PTRLO
	CMP	#<MYORG
	LDA	PTRHI
	SBC	#>MYORG
	BCS	.ltoobig	; PTR >= MYORG

	LDA	XBUF,X
	LDY	#0
	STA	(PTRLO),Y
	INC	PTRLO		; increment BASIC ptr
	BNE	.lnext
	INC	PTRHI
.lnext
	INX
	CPX	#$82		; end of the 128 data bytes?
	BNE	.lloop

	JSR	XRECV		; next block, or EOT
	LDX	XFINAL
	BNE	.ldone
	LDX	#2		; data starts at XBUF+2
	BNE	.lloop		; always

.ltoobig
	LDA	#"M"		; out of memory
	JMP	XERROR
.lempty
	LDA	#"E"		; empty file
	JMP	XERROR

.ldone
	; PTR is one past the last byte stored. Tell BASIC the program
	; ends there, so its variables start after it.

	; If $7A/$7B holds $0401 (start of BASIC) this is BASIC 1.
	LDX	$007A
	CPX	#<SOB
	BNE	.lbas4
	LDX	$007B
	CPX	#>SOB
	BNE	.lbas4

	LDX	PTRLO
	STX	BAS1_SOV	; Set New Start of Variables
	STX	BAS1_SOA	; Set New Start of Arrays
	STX	BAS1_EOA	; Set New End of Arrays
	LDX	PTRHI
	STX	BAS1_SOV+1
	STX	BAS1_SOA+1
	STX	BAS1_EOA+1

.lbas4
	; The BASIC 2/4 pointers are in BASIC 1's input buffer, so it
	; is safe to set them whatever the BASIC version.
	LDX	PTRLO
	STX	BAS4_SOV	; Set New Start of Variables
	STX	BAS4_SOA	; Set New Start of Arrays
	STX	BAS4_EOA	; Set New End of Arrays
	LDX	PTRHI
	STX	BAS4_SOV+1
	STX	BAS4_SOA+1
	STX	BAS4_EOA+1

	LDA	#<L_DONE
	LDY	#>L_DONE
	JSR	PRINTSTR
	RTS

.bsave
	LDA	#0
	STA	SAVEB		; Clear BASIC save flag

	JSR	CLRSCR

	LDX	#0
	LDY	#0
	JSR	GOTOXY

	LDA	#<S_WAIT
	LDY	#>S_WAIT
	JSR	PRINTSTR

	LDX	#0
	LDY	#2
	JSR	GOTOXY

; Begin Saving

	JSR	XINITTX	; Initialize first XMODEM packet.

	LDX	#0
	STX	BTMP1
	LDX	#<SOB
	STX	PTRLO
	LDY	#>SOB
	STY	PTRHI

	LDX	BTMP1
	LDY	#0
	LDA	(PTRLO),Y
	STA	ENDLO		; Store end lo byte

; send SOB address
	LDA	#<SOB
	JSR	XSEND
	LDA	#>SOB
	JSR	XSEND

	LDA	ENDLO

.sloop
	LDX	BTMP1
	LDY	#0
	LDA	(PTRLO),Y
	CPX	#$01
	BNE	.read2
	STA	ENDHI		; store end hi byte

	INX
	STX	BTMP1		; increment BTMP1

	CMP	#0			; check for hi byte of zero
	BNE	.read2		; continue if not zero
	LDA	ENDLO
	CMP	#0			; check for lo byte also zero
	BEQ	.savend		; reached program end

	LDA	ENDHI		; restore value in accumulator

.read2

	LDX	BTMP1
	CPX	#0
	BNE	.read3
	INX
	STX	BTMP1		; increment BTMP1

.read3

	JSR	XSEND		; send BASIC program byte

; increment BASIC ptr
	INC	PTRLO
	BNE	.inc16enb
	INC	PTRLO+1
.inc16enb

	LDX	PTRHI
	CPX	ENDHI		; cmp step ptr to end hi
	BNE	.sloop		; keep reading
	LDX	PTRLO
	CPX	ENDLO		; cmp step ptr to end lo
	BNE	.sloop		; keep reading

; reached the end of the current BASIC line, check for next pointer
	LDY	#0
	LDA	(PTRLO),Y
.newlo

	PHA
	JSR	XSEND		; send the byte
	PLA

	STA	ENDLO		; save the new ENDLO byte for the next line

	LDX	#1
	STX	BTMP1		; set BTMP1 to read the ENDHI byte next

; increment BASIC ptr
	INC	PTRLO
	BNE	.inc16enc
	INC	PTRLO+1
.inc16enc

	JMP	.sloop

.savend
; end of BASIC SAVE code

	LDA	ENDHI
	JSR	XSEND		; send final end hi byte

	JSR	XFINISH		; finish transfer

	LDA	#<S_DONE
	LDY	#>S_DONE
	JSR	PRINTSTR

	RTS

L_PROMPT
	DC.B	"HIT ANY KEY WHEN SENDER IS READY. ",0

S_WAIT
	DC.B	"SENDING... CLR/HOME CANCELS",0

S_DONE
	DC.B	"SAVING DONE!",0

L_WAIT
	DC.B	"RECEIVING... CLR/HOME CANCELS",0

L_DONE
	DC.B	"LOADING DONE!",0
