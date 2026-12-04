import pygame
import time
import random
from dataclasses import dataclass
from constants import *
import math
from copy import deepcopy

def rotateArray(array, direction):
    if direction == CLOCKWISE:
        return [list(row) for row in zip(*array[::-1])]
    elif direction == COUNTER_CLOCKWISE:
        return [list(row) for row in zip(*array)][::-1]
    return array

@dataclass
class invalidTiles:
    underList: list
    collisionList: list
    aboveList: list
    sideList: list
    allList: list

class Board:
    def __init__(self, x, y, screen, numTilesX = 10, numTilesY = 20, tileSize = 30, borderWidth = 1, outerBorderWidth = 7):
        self.x = x
        self.y = y
        
        self.hiddenTilesY = 4
        self.numTilesX = numTilesX
        self.numTilesY = numTilesY + self.hiddenTilesY
        
        self.visibleTilesY = numTilesY
        self.visibleTilesX = numTilesX
        
        self.screen = screen
        self.tileSize = tileSize
        self.borderWidth = borderWidth
        self.outerBorderWidth = outerBorderWidth
        self.tiles = [[EMPTY] * numTilesX for _ in range(numTilesY + self.hiddenTilesY)] #y, x
        
        self.level = 1
        self.lastUpdateTime = time.perf_counter()
        self.updateDelay = self.levelToDelay(self.level)
        self.accumulator = 0
        
        self.nextPieces = list(PIECES.keys())
        self.randomizePieces()
        self.currentPieceIndex = 0
        self.isGameOver = False
        
        self.holdPiece = None
        self.holdAvailable = True
        self.holdSizeMultiplier = 0.7
        self.holdWidth = (tileSize * 5) * self.holdSizeMultiplier
        self.holdHeight = (tileSize * 3) * self.holdSizeMultiplier
        self.holdChamferLength = 10 * (tileSize/30) #i made it change the length depending on the tilesize
        
        self.piecePos = (0,0)
        self.pieceArray = []
        self.pieceType = None
        self.isPieceActive = False
        self.pieceColor = None
        self.pieceRot = 0 #0 is the default, 1 is right, 2 is down, 3 is left
        self.spawnNextPiece()
        
        #i just took these values from the default tetr.io handling values
        #in Milliseconds
        self.delayedAutoShift = 167
        self.autoRepeatRate = 33
        self.lastShiftTime = time.perf_counter()
        self.shiftDir = 0 #right is 1 and left is -1
        self.delayOver = False
        self.initialPressTime = time.perf_counter()
        self.isSoftDropping = False
        
        self.lockDelay = 500 #in milliseconds
        self.maxResets = 15
        self.resetCounter = 0
        self.lowestRow = 0
        self.lockTimer = 0
        
        self.pieceRenderSurface = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        
    def randomizePieces(self):
        random.shuffle(self.nextPieces)
        
    def getTile(self, x, y):
        if 0 <= y < len(self.tiles) and 0 <= x < len(self.tiles[y]):
            return self.tiles[y][x]
        return None
    
    def levelToDelay(self, level):
        #returns the delay in milliseconds
        level = max(min(level, 20), 0)
        return ((0.8 - (level - 1) * 0.007) ** (level - 1)) * 1000
        
    def rotatePiece(self, direction):
        self.pieceArray = rotateArray(self.pieceArray, direction)
        newRot = (self.pieceRot + direction) % 4
        checksList = []
        
        if self.pieceType == "I":
            checksList = I_CW if direction == CLOCKWISE else I_CCW
        elif self.pieceType in "JLSTZ":
            checksList = JLSTZ_CW if direction == CLOCKWISE else JLSTZ_CCW
        else:
            checksList = [[(0,0)],[(0,0)],[(0,0)],[(0,0)]]
        
        originalPos = self.piecePos
        valid = False
        for check in checksList[self.pieceRot]:
            self.piecePos = (originalPos[0] + check[0], originalPos[1] - check[1])
            tiles = self.getInvalidTiles()

            if not tiles.allList:
                valid = True
                self.pieceRot = newRot
                break
                
        if not valid:
            self.piecePos = originalPos
            self.pieceArray = rotateArray(self.pieceArray, -direction)
        else:
            self.softResetLock()
            
    def isPieceGrounded(self):
        self.piecePos = (self.piecePos[0], self.piecePos[1] + 1)
        tiles = self.getInvalidTiles()
        self.piecePos = (self.piecePos[0], self.piecePos[1] - 1)
        return (tiles.underList or tiles.collisionList)
    
    def drawDropOutline(self):
        x = self.x - (self.visibleTilesX * self.tileSize)/2
        y = self.y - (self.visibleTilesY * self.tileSize)/2
        pieceX = x + (self.piecePos[0] * self.tileSize)
        
        originalY = self.piecePos[1]
        while True:
            self.piecePos = (self.piecePos[0], self.piecePos[1] + 1)
            tiles = self.getInvalidTiles()
            if tiles.underList or tiles.collisionList:
                self.piecePos = (self.piecePos[0], self.piecePos[1] - 1)
                
                pieceY = y + (self.piecePos[1] * self.tileSize)
                if self.piecePos[1] != originalY:
                    self.renderPiece(pieceX, pieceY, self.tileSize, self.pieceArray, (64, 64, 64), width = round(self.tileSize * 0.2), opacity = 0.8)
                break
        self.piecePos = (self.piecePos[0], originalY)
    
    def renderGridLines(self, x, y):
        for row in range(self.visibleTilesY + 1):
            drawY = (row * self.tileSize) + y
            pygame.draw.line(self.screen, GRID_LINE_COLOR, (x, drawY), (x + (self.tileSize * self.visibleTilesX), drawY), self.borderWidth)
        
        for col in range(self.visibleTilesX + 1):
            drawX = (col * self.tileSize) + x
            pygame.draw.line(self.screen, GRID_LINE_COLOR, (drawX, y), (drawX, y + (self.tileSize * self.visibleTilesY)), self.borderWidth)
    
    def swapHoldPiece(self):
        if self.holdAvailable:
            self.holdAvailable = False
            newPiece = self.holdPiece
            self.holdPiece = self.pieceType
            
            if newPiece:
                print("spawning piece: ", newPiece)
                self.spawnPiece(newPiece)
            else:
                print("spawning next piece")
                self.holdPiece = self.pieceType
                self.spawnNextPiece()
                
    
    #returns all the tiles that are out of bounds or collide with other tiles
    #this is like the most important function in this code
    def getInvalidTiles(self):
        collidingTiles = []
        belowTiles = []
        sideTiles = []
        aboveTiles = []
        allTiles = []
        for row, rowList in enumerate(self.pieceArray):
            for col, tile in enumerate(rowList):
                if tile:
                    globalY = row + self.piecePos[1] + self.hiddenTilesY
                    globalX = col + self.piecePos[0]
                    pos = (globalX, globalY)
                    
                    #if the tile goes out of bounds above the grid
                    if globalY < 0:
                        aboveTiles.append(pos)
                    
                    #if the tile goes out of bounds under the grid
                    if globalY > (self.numTilesY - 1):
                        belowTiles.append(pos)
                        
                    #if the tiles goes out of bounds on the left or right side
                    if 0 > globalX or globalX > (self.numTilesX - 1):
                        sideTiles.append(pos)

                    #if the tile collides with another
                    if self.getTile(globalX, globalY) != EMPTY and self.getTile(globalX, globalY) != None:
                        collidingTiles.append(pos)
                        
        #combine all these lists into one list
        allTiles = list(dict.fromkeys(belowTiles + collidingTiles + aboveTiles + sideTiles))
        return invalidTiles(belowTiles, collidingTiles, aboveTiles, sideTiles, allTiles)
    
    def drawHoldCounter(self):
        x = self.x - (self.tileSize * self.visibleTilesX)/2 - self.outerBorderWidth
        y = self.y - (self.tileSize * self.visibleTilesY)/2 - self.outerBorderWidth
        points = [
            (x, y),
            (x - self.holdWidth, y),
            (x - self.holdWidth, (y + self.holdHeight) - self.holdChamferLength),
            ((x - self.holdWidth) + self.holdChamferLength, y + self.holdHeight),
            (x, y + self.holdHeight)
        ]
        
        pygame.draw.polygon(self.screen, EMPTY, points)
        pygame.draw.polygon(self.screen, BORDER_COLOR, points, 3)
        
        drawSize = self.holdSizeMultiplier * self.tileSize
        if self.holdPiece:
            pieceDrawX = x - self.holdWidth
            pieceDrawX += (self.holdWidth - (drawSize * len(PIECES[self.holdPiece][0])))/2
            
            pieceDrawY = y
            pieceHeight = 3 if self.holdPiece == "I" else 2
            pieceDrawY += (self.holdHeight - (drawSize * pieceHeight))/2
            
            color = PIECES[self.holdPiece][1] if self.holdAvailable else NO_HOLD_COLOR
            self.renderPiece(pieceDrawX, pieceDrawY, drawSize, PIECES[self.holdPiece][0], color)
    
    def isLockedOut(self):
        for row, rowList in enumerate(self.pieceArray):
            if any(rowList):
                boardRow = row + self.piecePos[1]
                if boardRow >= 0:
                    return False
        return True
    
    def lockPiece(self):
        if self.isLockedOut():
            self.isGameOver = True
        self.connectPiece()
        self.updateRows()
        self.spawnNextPiece()
        self.holdAvailable = True
    
    def getFilledRows(self):
        filledRows = list(range(self.numTilesY))
        
        for row in range(self.numTilesY):
            for col in range(self.visibleTilesX):
                tile = self.tiles[row][col]
                if tile == EMPTY:
                    filledRows.remove(row)
                    break
        return filledRows
    
    def deleteFilledRows(self, rowsList):
        if not rowsList:
            return 
        
        remainingRows = [self.tiles[row] for row in range(self.numTilesY) if row not in rowsList]
        emptyRows = [[EMPTY] * self.numTilesX for _ in range(len(rowsList))]

        self.tiles = emptyRows + remainingRows
        
    #it will put the tiles from the piece onto the global tiles list
    def connectPiece(self):
        for row, rowList in enumerate(self.pieceArray):
            for col, tile in enumerate(rowList):
                if tile:
                    globalY = row + self.piecePos[1] + self.hiddenTilesY
                    globalX = col + self.piecePos[0]
                    if self.getTile(globalX, globalY) != None:
                        self.tiles[globalY][globalX] = self.pieceColor
    
    def hardDrop(self):
        while True:
            self.piecePos = (self.piecePos[0], self.piecePos[1] + 1)
            tiles = self.getInvalidTiles()
            if tiles.underList or tiles.collisionList:
                self.piecePos = (self.piecePos[0], self.piecePos[1] - 1)
                self.lockPiece()
                break
            
    def softResetLock(self):
        #print("tick")
        if self.resetCounter >= self.maxResets:
            return
        self.resetCounter += 1
        self.lockTimer = 0
    
    def resetLock(self):
        self.resetCounter = 0
        self.lockTimer = 0
            
    def pieceTick(self):
        grounded = False
        for _ in range(2):
            self.piecePos = (self.piecePos[0], self.piecePos[1] + 1)
            tiles = self.getInvalidTiles()
            if tiles.underList or tiles.collisionList:
                self.piecePos = (self.piecePos[0], self.piecePos[1] - 1)
                grounded = True
                break
            
        if not grounded:
            self.piecePos = (self.piecePos[0], self.piecePos[1] - 1)
    
    def renderPiece(self, x, y, tileSize, pieceList, color, width = 0, opacity = 1):
        #opacity must be between 0 and 1
        self.pieceRenderSurface.fill((0,0,0,0))
        
        for row, rowList in enumerate(pieceList):
            for col, tile in enumerate(rowList):
                tileX = (col * tileSize) + x
                tileY = (row * tileSize) + y
                
                if tile:
                    if tileY > (self.y - (self.tileSize * self.visibleTilesY)/2 - self.tileSize):
                        pygame.draw.rect(self.pieceRenderSurface, color + (round(255 * opacity),), (tileX, tileY, tileSize + 1, tileSize + 1), width)

        self.screen.blit(self.pieceRenderSurface, (0,0))
        
    #1 = right, -1 = left
    def movePiece(self, dir):
        self.piecePos = (self.piecePos[0] + dir, self.piecePos[1])
        tiles = self.getInvalidTiles()
        if tiles.sideList or tiles.collisionList:
            self.piecePos = (self.piecePos[0] - dir, self.piecePos[1])
        else:
            self.softResetLock()
           
    def newInputStart(self, dir):
        self.shiftDir = dir
        self.delayOver = False
        self.initialPressTime = time.perf_counter()
        self.movePiece(dir)
        
    def updateRows(self):
        filledRows = self.getFilledRows()
        self.deleteFilledRows(filledRows)
        
    def checkLocking(self, dt):
        #if the piece falls below the lowest point we reset the timer
        if self.piecePos[1] > self.lowestRow:
            self.lowestRow = self.piecePos[1]
            self.resetLock()
            
                    
        #if its on the ground we increase the lock timer
        if self.isPieceGrounded():
            self.lockTimer += dt
            #if it has reached the lock delay then we lock it
            if self.lockTimer >= self.lockDelay/1000:
                self.lockPiece()
    
    
    def handleInput(self):
        keys = pygame.key.get_pressed()
        
        #if no keys are being pressed then we set the direction to 0
        if not keys[pygame.K_RIGHT] and not keys[pygame.K_LEFT]:
            self.shiftDir = 0
            
        self.isSoftDropping = keys[pygame.K_DOWN]
        
        timeNow = time.perf_counter()
        keyDirs = {1:keys[pygame.K_RIGHT], -1:keys[pygame.K_LEFT]}
        for dir, keyList in keyDirs.items():
            if keyList:
                if self.shiftDir != dir:
                    self.newInputStart(dir)
                    
                if self.delayOver:
                    if (timeNow - self.lastShiftTime) >= self.autoRepeatRate/1000:
                        self.movePiece(dir)
                        self.lastShiftTime = timeNow
                else:
                    if (timeNow - self.initialPressTime) >= self.delayedAutoShift/1000:
                        self.delayOver = True

    def spawnPiece(self, pieceType):
        self.pieceColor = PIECES[pieceType][1]
        self.pieceArray = PIECES[pieceType][0]
        width = len(self.pieceArray[0])
        spawnX = math.floor(self.visibleTilesX/2 - width/2)
        
        self.pieceType = pieceType
        self.pieceRot = 0
        self.resetLock()
        
        #try moving it down instantly
        self.piecePos = (spawnX, -1)
        if self.getInvalidTiles().collisionList:
            #if something is blocking it then move it up 
            self.piecePos = (spawnX, -2)
            if self.getInvalidTiles().collisionList:
                #if its still being blocked then its a blockout so game over
                self.isGameOver = True
                return
                
        self.lowestRow = self.piecePos[1]
    
    def spawnNextPiece(self):
        pieceType = self.nextPieces[self.currentPieceIndex]
        
        self.currentPieceIndex += 1
        if self.currentPieceIndex > len(self.nextPieces) - 1:
            self.currentPieceIndex = 0
            self.randomizePieces()
            
        self.spawnPiece(pieceType)
    
    def render(self):
        x = self.x - (self.visibleTilesX * self.tileSize)/2
        y = self.y - (self.visibleTilesY * self.tileSize)/2
        
        borderW = self.outerBorderWidth
        bgW = (self.tileSize * self.visibleTilesX) + (borderW * 2)
        bgH = (self.tileSize * self.visibleTilesY) + (borderW * 2)
        bgX = x - borderW
        bgY = y - borderW
        pygame.draw.rect(self.screen, BORDER_COLOR, (bgX, bgY, bgW, bgH), border_radius=5)
        
        for row in range(self.visibleTilesY):
            for col in range(self.visibleTilesX):
                tile = self.tiles[row + self.hiddenTilesY][col]
                
                tileX = (col * self.tileSize) + x
                tileY = (row * self.tileSize) + y
                
                pygame.draw.rect(self.screen, tile, (tileX, tileY, self.tileSize, self.tileSize))
        
        pieceX = x + (self.piecePos[0] * self.tileSize)
        pieceY = y + (self.piecePos[1] * self.tileSize)
        
        opacity = min(1, max((self.lockTimer / (self.lockDelay/1000)), 0))
        opacity = 1 - (opacity * 0.5)
        if self.lockTimer == 0:
            opacity = 1
        
        self.drawDropOutline()
        self.renderPiece(pieceX, pieceY, self.tileSize, self.pieceArray, self.pieceColor, opacity = opacity)
        self.renderGridLines(x, y)
        self.drawHoldCounter()
    
    def update(self, dt):
        self.accumulator += (dt * 20) if self.isSoftDropping else dt
        
        self.checkLocking(dt)
        while self.accumulator > (self.updateDelay/1000):
            self.pieceTick()
            self.accumulator -= self.updateDelay/1000